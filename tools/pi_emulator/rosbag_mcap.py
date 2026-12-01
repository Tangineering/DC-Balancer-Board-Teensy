"""A rosbag2-layout MCAP writer for the laptop live EMS (WQ-077, D-148).

`ros2 bag record -a -o <bag>` on the Pi writes a folder <bag>/ holding
<bag>_0.mcap and metadata.yaml.  This module writes the same layout from the
in-process graph of tools/pi_emulator/rosshim.py, so tools/rosbag_analysis/
(mcap_ros2.reader.read_ros2_messages, which wants one .mcap in the folder)
reads a laptop run unchanged.

The file follows the MCAP specification (https://mcap.dev/spec) with the
`ros2` profile:
  magic, Header(profile "ros2"), then per topic one Schema (encoding
  "ros2msg": the Float64MultiArray definition text exactly as the Pi's bags
  carry it; the rcl_interfaces/msg/Log text with its comments left out) and one
  Channel (message encoding "cdr", the rosbag2 channel metadata), then
  Message records in write order with non-decreasing log times, DataEnd,
  Footer (no summary section) and the closing magic.
The records are not chunked (the Pi's bags hold zstd chunks); MCAP readers
read both.  A file whose run ends without close() (a crash, a killed
process) lacks DataEnd, Footer and the closing magic, and mcap_ros2 reads NO
message of it.  repair() terminates such a file after its last complete
record and writes metadata.yaml; the emulator runs repair_tree() over the
runs folder at startup and in `correlate` (review P1).

Writes happen on one writer thread fed by a queue, so a publishing node
never waits on the disk (review S1).

Message payloads are CDR (little-endian, encapsulation 00 01 00 00):
  std_msgs/msg/Float64MultiArray  layout.dim (sequence, written empty),
                                  layout.data_offset (uint32), data (float64[])
  rcl_interfaces/msg/Log          stamp (int32 sec, uint32 nanosec), level
                                  (uint8), name, msg, file, function (string),
                                  line (uint32)
The byte layout was checked against messages of
logs/rosbags/rosbag_sdp_2026-10-28_20-46-53 (tools/test_pi_live.py).

Stdlib only; Python 3.8 compatible.
"""

import io
import os
import struct
import threading
import time

try:
    import queue
except ImportError:                     # pragma: no cover
    import Queue as queue               # noqa: N813

MAGIC = b"\x89MCAP0\r\n"
OP_HEADER, OP_FOOTER, OP_SCHEMA, OP_CHANNEL, OP_MESSAGE, OP_DATA_END = 0x01, 0x02, 0x03, 0x04, 0x05, 0x0F

F64MA = "std_msgs/msg/Float64MultiArray"
LOG = "rcl_interfaces/msg/Log"

# Message definition texts as the Pi's bags carry them (rosbag2 on Jazzy).
F64MA_DEF = (
    "# This was originally provided as an example message.\n"
    "# It is deprecated as of Foxy\n"
    "# It is recommended to create your own semantically meaningful message.\n"
    "# However if you would like to continue using this please use the equivalent in example_msgs.\n"
    "\n"
    "# Please look at the MultiArrayLayout message definition for\n"
    "# documentation on all multiarrays.\n"
    "\n"
    "MultiArrayLayout  layout        # specification of data layout\n"
    "float64[]         data          # array of data\n"
    "\n"
    "================================================================================\n"
    "MSG: std_msgs/MultiArrayLayout\n"
    "# This was originally provided as an example message.\n"
    "# It is deprecated as of Foxy\n"
    "# It is recommended to create your own semantically meaningful message.\n"
    "# However if you would like to continue using this please use the equivalent in example_msgs.\n"
    "\n"
    "# The multiarray declares a generic multi-dimensional array of a\n"
    "# particular data type.  Dimensions are ordered from outer most\n"
    "# to inner most.\n"
    "#\n"
    "# Accessors should ALWAYS be written in terms of dimension stride\n"
    "# and specified outer-most dimension first.\n"
    "#\n"
    "# multiarray(i,j,k) = data[data_offset + dim_stride[1]*i + dim_stride[2]*j + k]\n"
    "#\n"
    "# A standard, 3-channel 640x480 image with interleaved color channels\n"
    "# would be specified as:\n"
    "#\n"
    "# dim[0].label  = \"height\"\n"
    "# dim[0].size   = 480\n"
    "# dim[0].stride = 3*640*480 = 921600  (note dim[0] stride is just size of image)\n"
    "# dim[1].label  = \"width\"\n"
    "# dim[1].size   = 640\n"
    "# dim[1].stride = 3*640 = 1920\n"
    "# dim[2].label  = \"channel\"\n"
    "# dim[2].size   = 3\n"
    "# dim[2].stride = 3\n"
    "#\n"
    "# multiarray(i,j,k) refers to the ith row, jth column, and kth channel.\n"
    "\n"
    "MultiArrayDimension[] dim # Array of dimension properties\n"
    "uint32 data_offset        # padding bytes at front of data\n"
    "\n"
    "================================================================================\n"
    "MSG: std_msgs/MultiArrayDimension\n"
    "# This was originally provided as an example message.\n"
    "# It is deprecated as of Foxy\n"
    "# It is recommended to create your own semantically meaningful message.\n"
    "# However if you would like to continue using this please use the equivalent in example_msgs.\n"
    "\n"
    "string label   # label of given dimension\n"
    "uint32 size    # size of given dimension (in type units)\n"
    "uint32 stride  # stride of given dimension\n")

LOG_DEF = (
    "uint8 DEBUG=10\nuint8 INFO=20\nuint8 WARN=30\nuint8 ERROR=40\nuint8 FATAL=50\n"
    "\n"
    "builtin_interfaces/Time stamp\n"
    "uint8 level\n"
    "string name\n"
    "string msg\n"
    "string file\n"
    "string function\n"
    "uint32 line\n"
    "\n"
    "================================================================================\n"
    "MSG: builtin_interfaces/Time\n"
    "int32 sec\n"
    "uint32 nanosec\n")

TYPE_HASH = {
    F64MA: "RIHS01_1025ddc6b9552d191f89ef1a8d2f60f3d373e28b283d8891ddcc974e8c55397f",
    LOG: "RIHS01_e28ce254ca8abc06abf92773b74602cdbf116ed34fbaf294fb9f81da9f318eac",
}
DEFS = {F64MA: F64MA_DEF, LOG: LOG_DEF}

_QOS_TEMPLATE = (
    "- history: unknown\n  depth: 0\n  reliability: %s\n  durability: %s\n"
    "  deadline:\n    sec: 9223372036\n    nsec: 854775807\n"
    "  lifespan:\n    sec: %s\n    nsec: %s\n"
    "  liveliness: automatic\n"
    "  liveliness_lease_duration:\n    sec: 9223372036\n    nsec: 854775807\n"
    "  avoid_ros_namespace_conventions: false")


def qos_yaml(reliable=True, rosout=False):
    if rosout:
        return _QOS_TEMPLATE % ("reliable", "transient_local", "10", "0")
    return _QOS_TEMPLATE % ("reliable" if reliable else "best_effort", "volatile",
                            "9223372036", "854775807")


# ── CDR ───────────────────────────────────────────────────────────────────────
CDR_LE = b"\x00\x01\x00\x00"


class _Cdr(object):
    """Little-endian CDR; alignment counts from the end of the 4-byte
    encapsulation header."""

    def __init__(self):
        self.b = bytearray(CDR_LE)

    def align(self, n):
        pos = len(self.b) - 4
        pad = (-pos) % n
        self.b.extend(b"\x00" * pad)

    def u8(self, v):
        self.b.extend(struct.pack("<B", v & 0xFF))

    def u32(self, v):
        self.align(4)
        self.b.extend(struct.pack("<I", v & 0xFFFFFFFF))

    def i32(self, v):
        self.align(4)
        self.b.extend(struct.pack("<i", v))

    def string(self, s):
        raw = s.encode("utf-8") + b"\x00"
        self.u32(len(raw))
        self.b.extend(raw)

    def f64_seq(self, vals):
        self.u32(len(vals))
        if vals:
            self.align(8)
            self.b.extend(struct.pack("<%dd" % len(vals), *vals))


def cdr_float64_multiarray(data, data_offset=0):
    c = _Cdr()
    c.u32(0)                    # layout.dim: empty sequence
    c.u32(data_offset)          # layout.data_offset
    c.f64_seq([float(x) for x in data])
    return bytes(c.b)


def cdr_log(stamp_ns, level, name, msg, file="", function="", line=0):
    c = _Cdr()
    c.i32(int(stamp_ns // 1000000000))
    c.u32(int(stamp_ns % 1000000000))
    c.u8(level)
    c.string(name)
    c.string(msg)
    c.string(file)
    c.string(function)
    c.u32(line)
    return bytes(c.b)


def decode_float64_multiarray(payload):
    """The inverse of cdr_float64_multiarray (tests, and the reader below)."""
    if payload[:4] != CDR_LE:
        raise ValueError("not little-endian CDR")
    pos = 4
    ndim = struct.unpack_from("<I", payload, pos)[0]
    pos += 4
    if ndim:
        raise ValueError("layout.dim not empty")
    pos += 4                                   # data_offset
    n = struct.unpack_from("<I", payload, pos)[0]
    pos += 4
    if n:
        pos += (-(pos - 4)) % 8
    return list(struct.unpack_from("<%dd" % n, payload, pos))


# ── MCAP records ──────────────────────────────────────────────────────────────
def _str(s):
    raw = s.encode("utf-8")
    return struct.pack("<I", len(raw)) + raw


def _map(d):
    body = b"".join(_str(k) + _str(v) for k, v in sorted(d.items()))
    return struct.pack("<I", len(body)) + body


def _record(op, content):
    return struct.pack("<BQ", op, len(content)) + content


class BagWriter(object):
    """One rosbag2 folder: <parent>/<name>/<name>_0.mcap + metadata.yaml.

    record() / rosout() take the rosshim Graph's calls from any thread: they
    serialize the message and put it on a queue, and one writer thread does
    every file write and the 1 s flush (review S1: a slow disk never stalls a
    node's publish).  close() drains the queue, then writes DataEnd, Footer,
    the closing magic and metadata.yaml."""

    def __init__(self, parent, name, library="pi_emulator rosbag_mcap (WQ-077)"):
        self.name = name
        self.dir = os.path.join(parent, name)
        os.makedirs(self.dir)
        self.file_name = "%s_0.mcap" % name
        self.path = os.path.join(self.dir, self.file_name)
        self._fh = io.open(self.path, "wb")
        self._lock = threading.Lock()
        self._schemas = {}
        self._channels = {}         # topic -> (id, type, reliable)
        self._counts = {}
        self._last_t = 0
        self._first_t = None
        self._last_flush = time.monotonic()
        self.messages = 0
        self.dropped = 0
        self.closed = False
        self.write_error = None
        self._fh.write(MAGIC)
        self._fh.write(_record(OP_HEADER, _str("ros2") + _str(library)))
        self._q = queue.Queue(maxsize=20000)
        self._thread = threading.Thread(target=self._writer, name="rosbag-writer")
        self._thread.daemon = True
        self._thread.start()

    # -- writer thread -----------------------------------------------------------
    def _writer(self):
        while True:
            try:
                item = self._q.get(timeout=0.5)
            except queue.Empty:
                item = None
            if item is _STOP:
                break
            try:
                if item is not None:
                    self._write_now(*item)
                now = time.monotonic()
                if now - self._last_flush >= 1.0:
                    self._last_flush = now
                    self._fh.flush()
            except (OSError, ValueError) as exc:
                self.write_error = repr(exc)

    def _schema_id(self, type_name):
        sid = self._schemas.get(type_name)
        if sid is None:
            sid = len(self._schemas) + 1
            self._schemas[type_name] = sid
            data = DEFS[type_name].encode("utf-8")
            self._fh.write(_record(OP_SCHEMA, struct.pack("<H", sid) + _str(type_name)
                                   + _str("ros2msg") + struct.pack("<I", len(data)) + data))
        return sid

    def _channel_id(self, topic, type_name, reliable=True):
        ch = self._channels.get(topic)
        if ch is None:
            sid = self._schema_id(type_name)
            cid = len(self._channels) + 1
            meta = {"offered_qos_profiles": qos_yaml(reliable, topic == "/rosout"),
                    "topic_type_hash": TYPE_HASH[type_name]}
            self._fh.write(_record(OP_CHANNEL, struct.pack("<HH", cid, sid) + _str(topic)
                                   + _str("cdr") + _map(meta)))
            ch = (cid, type_name, reliable)
            self._channels[topic] = ch
        return ch[0]

    def _write_now(self, topic, type_name, payload, t_ns, reliable):
        cid = self._channel_id(topic, type_name, reliable)
        t = max(int(t_ns), self._last_t)           # non-decreasing in file order
        self._last_t = t
        if self._first_t is None:
            self._first_t = t
        self._fh.write(_record(OP_MESSAGE, struct.pack("<HIQQ", cid, 0, t, t) + payload))
        self._counts[topic] = self._counts.get(topic, 0) + 1
        self.messages += 1

    # -- producers (any thread) ------------------------------------------------------
    def _put(self, item):
        with self._lock:
            if self.closed:
                return
            try:
                self._q.put_nowait(item)
            except queue.Full:
                self.dropped += 1

    def record(self, topic, type_name, msg, t_ns, qos=None):
        if type_name != F64MA:
            return
        reliable = True
        if qos is not None:
            reliable = getattr(qos, "reliability", 1) != 2     # 2 = BEST_EFFORT
        self._put((topic, F64MA, cdr_float64_multiarray(msg.data), t_ns, reliable))

    def rosout(self, t_ns, level, name, msg, file="", function="", line=0):
        self._put(("/rosout", LOG, cdr_log(t_ns, level, name, msg, file or "",
                                           function or "", int(line or 0)), t_ns, True))

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
        self._q.put(_STOP)
        self._thread.join(10.0)
        try:
            self._fh.write(_record(OP_DATA_END, struct.pack("<I", 0)))
            self._fh.write(_record(OP_FOOTER, struct.pack("<QQI", 0, 0, 0)))
            self._fh.write(MAGIC)
        finally:
            self._fh.close()
        write_metadata(self.dir, self.file_name, self._channels, self._counts,
                       self._first_t, self._last_t, self.messages)


_STOP = object()


def write_metadata(bag_dir, file_name, channels, counts, first_t, last_t, messages):
    """metadata.yaml in the rosbag2 version-9 layout.  `channels` maps a
    topic to (id, type, reliable)."""
    start = first_t or 0
    dur = (last_t - start) if first_t is not None else 0
    lines = ["rosbag2_bagfile_information:", "  version: 9", "  storage_identifier: mcap",
             "  duration:", "    nanoseconds: %d" % dur, "  starting_time:",
             "    nanoseconds_since_epoch: %d" % start,
             "  message_count: %d" % messages, "  topics_with_message_count:"]
    for topic, (cid, type_name, reliable) in sorted(channels.items(), key=lambda kv: kv[1][0]):
        qos = qos_yaml(reliable, topic == "/rosout").replace("\n", "\n          ")
        lines += ["    - topic_metadata:", "        name: %s" % topic,
                  "        type: %s" % type_name, "        serialization_format: cdr",
                  "        offered_qos_profiles:", "          " + qos,
                  "        type_description_hash: %s" % TYPE_HASH.get(type_name, ""),
                  "      message_count: %d" % counts.get(topic, 0)]
    lines += ["  compression_format: \"\"", "  compression_mode: \"\"",
              "  relative_file_paths:", "    - %s" % file_name, "  files:",
              "    - path: %s" % file_name, "      starting_time:",
              "        nanoseconds_since_epoch: %d" % start, "      duration:",
              "        nanoseconds: %d" % dur, "      message_count: %d" % messages,
              "  custom_data: ~", "  ros_distro: none (pi_emulator rosshim, WQ-077)", ""]
    with io.open(os.path.join(bag_dir, "metadata.yaml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))


# ── repair of an unterminated bag (review P1) ─────────────────────────────────
def is_terminated(path):
    with io.open(path, "rb") as fh:
        fh.seek(0, 2)
        n = fh.tell()
        if n < 2 * len(MAGIC):
            return False
        fh.seek(n - len(MAGIC))
        return fh.read() == MAGIC


def repair(path):
    """Terminate a bag whose run ended without close() (a crash, a killed
    process): cut it after the last complete record, append DataEnd, Footer
    and the closing magic, and write metadata.yaml.  mcap_ros2 reads no
    message of an unterminated file.  Returns the number of messages kept, or
    None when the file was already terminated (or is not an MCAP file)."""
    with io.open(path, "rb") as fh:
        raw = fh.read()
    if raw[:8] != MAGIC or (len(raw) >= 16 and raw.endswith(MAGIC)):
        return None
    pos, end = 8, 8
    schemas, channels, counts = {}, {}, {}
    first_t = last_t = None
    messages = 0
    while pos + 9 <= len(raw):
        op, ln = struct.unpack_from("<BQ", raw, pos)
        if pos + 9 + ln > len(raw):
            break                                   # a record cut by the crash
        c = raw[pos + 9:pos + 9 + ln]
        if op in (OP_DATA_END, OP_FOOTER):
            break
        if op == OP_SCHEMA:
            sid = struct.unpack_from("<H", c, 0)[0]
            n = struct.unpack_from("<I", c, 2)[0]
            schemas[sid] = c[6:6 + n].decode("utf-8")
        elif op == OP_CHANNEL:
            cid, sid = struct.unpack_from("<HH", c, 0)
            n = struct.unpack_from("<I", c, 4)[0]
            topic = c[8:8 + n].decode("utf-8")
            reliable = b"best_effort" not in c
            channels[topic] = (cid, schemas.get(sid, ""), reliable)
        elif op == OP_MESSAGE:
            cid, _s, lt, _p = struct.unpack_from("<HIQQ", c, 0)
            for topic, ch in channels.items():
                if ch[0] == cid:
                    counts[topic] = counts.get(topic, 0) + 1
            first_t = lt if first_t is None else first_t
            last_t = lt
            messages += 1
        pos += 9 + ln
        end = pos
    with io.open(path, "r+b") as fh:
        fh.truncate(end)
        fh.seek(end)
        fh.write(_record(OP_DATA_END, struct.pack("<I", 0)))
        fh.write(_record(OP_FOOTER, struct.pack("<QQI", 0, 0, 0)))
        fh.write(MAGIC)
    write_metadata(os.path.dirname(path), os.path.basename(path), channels, counts,
                   first_t, last_t or 0, messages)
    return messages


def repair_tree(root):
    """repair() every unterminated rosbag_*/*.mcap under `root`;
    [(path, messages kept)]."""
    out = []
    if not root or not os.path.isdir(root):
        return out
    for dirpath, _dirs, files in os.walk(root):
        if not os.path.basename(dirpath).startswith("rosbag_"):
            continue
        for f in files:
            if f.endswith(".mcap"):
                p = os.path.join(dirpath, f)
                try:
                    n = repair(p)
                except (OSError, ValueError, struct.error):
                    continue
                if n is not None:
                    out.append((p, n))
    return out


# ── a minimal reader (tests; no mcap package needed) ─────────────────────────
def read_messages(path):
    """[(topic, schema name, log_time_ns, payload bytes)] of an unchunked MCAP."""
    with io.open(path, "rb") as fh:
        raw = fh.read()
    if raw[:8] != MAGIC:
        raise ValueError("not an MCAP file")
    pos = 8
    schemas, channels, out = {}, {}, []
    while pos + 9 <= len(raw):
        op, ln = struct.unpack_from("<BQ", raw, pos)
        pos += 9
        c = raw[pos:pos + ln]
        pos += ln
        if op == OP_SCHEMA:
            sid = struct.unpack_from("<H", c, 0)[0]
            n = struct.unpack_from("<I", c, 2)[0]
            schemas[sid] = c[6:6 + n].decode("utf-8")
        elif op == OP_CHANNEL:
            cid, sid = struct.unpack_from("<HH", c, 0)
            n = struct.unpack_from("<I", c, 4)[0]
            channels[cid] = (c[8:8 + n].decode("utf-8"), schemas.get(sid))
        elif op == OP_MESSAGE:
            cid, _seq, lt, _pt = struct.unpack_from("<HIQQ", c, 0)
            topic, sname = channels[cid]
            out.append((topic, sname, lt, bytes(c[22:])))
        elif op == OP_FOOTER:
            break
    return out
