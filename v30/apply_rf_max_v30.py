#!/usr/bin/env python3
"""Opt-in V30 receive-chain health policy; no modem or TX changes.
Run --self-test with a C++11 host compiler. Disabled by default.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HEADER = r'''#pragma once
#include <stdint.h>
namespace v30rf {
struct Sample {
  uint32_t now, good, bad, events, drops;
  int noise;
  bool idle;
};
enum Cause { Warming, Quiet, Healthy, ConsumerPressure, Interference,
             DecodeErrors, MissedEvents, CounterDiscontinuity };
struct Decision { Cause cause; bool recover; uint8_t streak; };
class Policy {
  bool initialized_ = false, recovered_ = false;
  Sample previous_{};
  uint32_t boot_ = 0, lastRecovery_ = 0;
  uint8_t streak_ = 0;
public:
  static constexpr uint32_t interval = 15000;
  static constexpr uint32_t bootGrace = 60000;
  static constexpr uint32_t cooldown = 300000;
  Decision observe(const Sample& s) {
    if (!initialized_) {
      initialized_ = true; previous_ = s; boot_ = s.now;
      return {Warming, false, 0};
    }
    const uint32_t elapsed = s.now - previous_.now;
    if (elapsed < interval) return {Warming, false, streak_};
    const uint32_t good = s.good - previous_.good;
    const uint32_t bad = s.bad - previous_.bad;
    const uint32_t events = s.events - previous_.events;
    const uint32_t drops = s.drops - previous_.drops;
    previous_ = s;
    // A long gap (e.g. spectrum app), reset or implausible counter delta
    // invalidates the window. Unsigned subtraction tolerates natural wrap.
    if (elapsed > 3 * interval || good > 10000 || bad > 10000 ||
        events > 10000 || drops > 10000) {
      streak_ = 0; return {CounterDiscontinuity, false, 0};
    }
    const uint32_t handled = good + bad;
    const uint32_t missed = events > handled ? events - handled : 0;
    const bool noisy = s.noise < 0 && s.noise >= -98;
    Cause cause = Quiet;
    if (drops) cause = ConsumerPressure;
    else if (noisy) cause = Interference;
    else if (missed >= 4) cause = MissedEvents;
    else if (handled >= 4 && bad >= 2 && bad * 1000UL >= handled * 250UL)
      cause = DecodeErrors;
    else if (handled) cause = Healthy;
    // CRC errors and strong noise alone do not prove a stuck receiver.
    // Unknown noise readings likewise cannot justify a calibration.
    const bool evidence = cause == MissedEvents && s.noise >= -160 && s.noise < -98;
    if (!evidence) streak_ = 0;
    else if (streak_ < 3) ++streak_;
    const bool ready = streak_ >= 2 && uint32_t(s.now - boot_) >= bootGrace &&
                       (!recovered_ || uint32_t(s.now - lastRecovery_) >= cooldown);
    return {cause, ready && s.idle, streak_};
  }
  void markRecovery(uint32_t now) {
    recovered_ = true; lastRecovery_ = now; streak_ = 0;
  }
};
}
'''

HOOK = r'''#if defined(MESH_OFFGRIDNL_V30) && defined(MESH_OFFGRIDNL_V30_RF_MAX) && MESH_OFFGRIDNL_V30_RF_MAX
#include "helpers/esp32/V30RfHealthMax.h"
namespace {
static v30rf::Policy v30_rf_policy;
static v30rf::Decision v30_rf_last{v30rf::Warming, false, 0};
static void v30RfMaintenanceMax() {
  static bool sampled = false;
  static uint32_t lastSample = 0;
  const uint32_t now = millis();
  if (sampled && uint32_t(now - lastSample) < v30rf::Policy::interval) return;
  sampled = true;
  lastSample = now;
  const v30rf::Sample sample{
    now, radio_driver.getPacketsRecv(), radio_driver.getPacketsRecvErrors(),
    radio_driver.getRxEvents(), radio_driver.getRxQueueDrops(),
    radio_driver.getNoiseFloor(),
    radio_driver.isInRecvMode() && !radio_driver.isReceiving()
  };
  v30_rf_last = v30_rf_policy.observe(sample);
  // Recheck hardware ownership/idle state immediately before touching RX.
  if (v30_rf_last.recover && radio_driver.isInRecvMode() && !radio_driver.isReceiving()) {
    radio_driver.resetAGC();
    radio_driver.triggerNoiseFloorCalibrate(0);
    v30_rf_policy.markRecovery(now);
  }
}
}
#endif
'''

def apply(root):
    root = Path(root)
    main = root / "src/main.cpp"
    header = root / "src/helpers/esp32/V30RfHealthMax.h"
    source = main.read_text()
    anchor = "#if defined(MESH_OFFGRIDNL_V26)\n// MeshOffGridNL V26 RF guard."
    old = "static void v26RfMaintenance() {\n"
    new = old + """#if defined(MESH_OFFGRIDNL_V30) && defined(MESH_OFFGRIDNL_V30_RF_MAX) && MESH_OFFGRIDNL_V30_RF_MAX
  v30RfMaintenanceMax();
  return;
#endif
"""
    if HOOK in source and new in source and header.exists() and header.read_text() == HEADER:
        return
    if source.count(anchor) != 1 or source.count(old) != 1 or "V30RfHealthMax.h" in source:
        raise ValueError("unexpected V26 RF guard baseline")
    if header.exists() and header.read_text() != HEADER:
        raise ValueError("refusing to overwrite an unrelated RF policy")
    header.parent.mkdir(parents=True, exist_ok=True)
    header.write_text(HEADER)
    main.write_text(source.replace(anchor, HOOK + "\n" + anchor, 1).replace(old, new, 1))

TEST = r'''#include "V30RfHealthMax.h"
#include <cassert>
using namespace v30rf;
int main() {
  Policy p;
  assert(!p.observe({0,0,0,0,0,-115,true}).recover);
  assert(!p.observe({15000,0,0,4,0,-115,true}).recover);
  assert(!p.observe({30000,0,0,8,0,-115,true}).recover);
  assert(!p.observe({45000,0,0,12,0,-115,true}).recover);
  assert(!p.observe({60000,0,0,16,0,-115,false}).recover);
  assert(p.observe({75000,0,0,20,0,-115,true}).recover);
  p.markRecovery(75000);
  assert(!p.observe({90000,0,0,24,0,-115,true}).recover);
  assert(!p.observe({105000,0,0,28,0,-115,true}).recover);
  assert(p.observe({120000,0,0,32,1,-115,true}).cause == ConsumerPressure);
  assert(p.observe({135000,0,0,36,1,-90,true}).cause == Interference);
  assert(p.observe({150000,2,2,40,1,-115,true}).cause == DecodeErrors);
  assert(!p.observe({165000,2,2,44,1,0,true}).recover);
  assert(p.observe({300000,2,2,50,1,-115,true}).cause == CounterDiscontinuity);
  assert(!p.observe({315000,2,2,54,1,-115,true}).recover);
  assert(!p.observe({330000,2,2,58,1,-115,true}).recover);
  assert(!p.observe({345000,2,2,62,1,-115,true}).recover);
  assert(!p.observe({360000,2,2,66,1,-115,true}).recover);
  assert(p.observe({375000,2,2,70,1,-115,true}).recover);
  assert(p.observe({390000,0,0,0,0,-115,true}).cause == CounterDiscontinuity);
  Policy wrap;
  wrap.observe({0xfffff000u,0xfffffffeu,0,0xfffffffeu,0,-115,true});
  assert(wrap.observe({0xfffff000u+15000u,1,0,1,0,-115,true}).cause == Healthy);
}
'''

def self_test():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "V30RfHealthMax.h").write_text(HEADER)
        (root / "test.cpp").write_text(TEST)
        compiler = shutil.which("c++")
        if not compiler:
            raise RuntimeError("C++ compiler not available")
        subprocess.run([compiler, "-std=c++11", "-Wall", "-Wextra", "-Werror",
                        str(root / "test.cpp"), "-o", str(root / "test")], check=True)
        subprocess.run([str(root / "test")], check=True)
        main = root / "src/main.cpp"
        main.parent.mkdir()
        main.write_text("#if defined(MESH_OFFGRIDNL_V26)\n// MeshOffGridNL V26 RF guard.\n"
                        "static void v26RfMaintenance() {\n}\n#endif\n")
        apply(root)
        first = main.read_text()
        apply(root)
        assert main.read_text() == first
        print("RF policy and patch idempotence tests passed")

if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: apply_rf_max_v30.py ROOT | --self-test")
    if sys.argv[1] == "--self-test":
        self_test()
    else:
        apply(sys.argv[1])
