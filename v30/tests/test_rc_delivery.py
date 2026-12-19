"""Compile the actual V30-patched sender and receive decision against a tiny mesh.
A flood instead of a zero-hop frame would never reach the pinned RAW receiver.
A failed enqueue or decrypt must not poison a later retry by the same sender.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

V30 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(V30))
from apply_delivery_v30 import apply


class DeliveryTests(unittest.TestCase):
    def test_patched_handoff(self):
        compiler = shutil.which("c++")
        self.assertIsNotNone(compiler)
        v29 = V30.parent / "v29"
        origin = (v29 / "apply_v29.py").read_text()
        sender = origin[origin.index("bool MyMesh::v29SendEmergencyRaw("):]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / "src"
            helpers = src / "helpers/esp32"
            helpers.mkdir(parents=True)
            (src / "ui-touch").mkdir()
            (src / "ui-touch/UITask.cpp").write_text(origin[:origin.index("snprintf(detail,")])
            (src / "MyMesh.cpp").write_text(sender[:sender.index("\n}") + 2])
            for name in ("V29EmergencyFabric.cpp", "V29EmergencyFabric.h"):
                shutil.copyfile(v29 / "overlay/src/helpers/esp32" / name, helpers / name)
            apply(root)
            apply(root)
            code = (helpers / "V29EmergencyFabric.cpp").read_text()
            def extract(name):
                i = code.index("bool V29EmergencyFabric::" + name + "(")
                return code[i:code.index("\n}", i) + 2] + "\n"

            source = r"""
#include <cassert>
#include <cstdint>
#include <cstring>
#include <cstddef>
#define MAX_PACKET_PAYLOAD 184
namespace mesh { struct Packet {}; }
struct MyMesh {
  int direct = 0;
  bool full = false;
  mesh::Packet packet;
  mesh::Packet* createRawData(const uint8_t*,size_t) { return full ? nullptr : &packet; }
  void sendZeroHop(mesh::Packet*) { ++direct; }
  bool v29SendEmergencyRaw(const uint8_t*,size_t);
  uint8_t self[32] = {23};
  const uint8_t* getSelfPubKey() const { return self; }
};
struct V29EmergencyFabric {
  enum { WIRE_MAX=184, MSG_ID_OFFSET=14, ORIGIN_OFFSET=30, PUB_KEY_SIZE=32,
         DEDUP_LEN=48, SEEN_CAP=85, EVENT_CAP=8 };
  uint8_t _seen[SEEN_CAP][DEDUP_LEN]{};
  uint16_t _seenNext = 0;
  bool _started=true, local=false, ok=false;
  unsigned _eventCount=0, relays=0;
  struct Event {};
  MyMesh instance;
  MyMesh* _mesh=&instance;
  bool verifyWire(const uint8_t*,size_t len) {return len==184;}
  bool recipientIsSelf(const uint8_t*) {return local;}
  bool decryptForSelf(const uint8_t*,size_t,Event&) {return ok;}
  void pushEvent(Event&) {++_eventCount;}
  bool queueWire(const uint8_t* bytes,size_t) {assert(bytes[5]==1);if(ok)++relays;return ok;}
  bool seenOrRemember(const uint8_t*,bool);
  bool onRawFrame(const uint8_t*,size_t);
};
"""
            source += (src / "MyMesh.cpp").read_text() + "\n"
            source += extract("seenOrRemember") + extract("onRawFrame")
            source += r"""
int main() {
  V29EmergencyFabric f;
  uint8_t b[184]={'M','2','9','E',1,2};
  b[14]=2; b[30]=1;
  assert(!f.instance.v29SendEmergencyRaw(nullptr,1));
  assert(f.instance.v29SendEmergencyRaw(b,sizeof b));
  f.instance.full=true;
  assert(!f.instance.v29SendEmergencyRaw(b,sizeof b) && f.instance.direct==1);
  assert(f.onRawFrame(b,sizeof b) && !f.relays);
  f.ok=true;
  assert(f.onRawFrame(b,sizeof b) && f.relays==1);
  assert(f.onRawFrame(b,sizeof b) && f.relays==1);
  b[30]=2; f.local=true; f.ok=false;
  assert(f.onRawFrame(b,sizeof b) && !f._eventCount);
  f.ok=true;
  assert(f.onRawFrame(b,sizeof b) && f._eventCount==1);
  assert(f.onRawFrame(b,sizeof b) && f._eventCount==1);
  b[30]=23;
  assert(f.onRawFrame(b,sizeof b) && f._eventCount==1);
}
"""
            unit = root / "probe.cpp"
            unit.write_text(source)
            exe = root / "probe"
            subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                            str(unit), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    unittest.main()
