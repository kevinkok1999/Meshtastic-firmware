#!/usr/bin/env python3
"""F1 packet-routing corpus tied to immutable MeshCore and V30 adapter."""
from __future__ import annotations

import pathlib
import subprocess
import tempfile
import urllib.request

REPO = pathlib.Path(__file__).resolve().parents[2]
TEST_CPP = pathlib.Path(__file__).with_name("test_transport.cpp")
ADAPTER_CPP = REPO / "v30/overlay/src/helpers/esp32/V30EmergencyTransport.cpp"
APPLIER = REPO / "v30/apply_v30.py"
MESHCORE_SHA = "edd7ed47f42acf6c64c9fcac551050fdbd531a09"
MESHCORE_URL = (
    "https://raw.githubusercontent.com/ALLFATHER-BV/meshcomod/"
    + MESHCORE_SHA
    + "/src/Mesh.cpp"
)


def require(text: str, marker: str) -> None:
    if marker not in text:
        raise AssertionError(f"actual-core fixture missing {marker!r}")


def main() -> None:
    try:
        with urllib.request.urlopen(MESHCORE_URL, timeout=20) as response:
            core = response.read().decode("utf-8")
    except Exception:
        core = pathlib.Path(__file__).with_name("meshcore_fixture.cpp").read_text(
            encoding="utf-8"
        )
    require(core, "case PAYLOAD_TYPE_RAW_CUSTOM")
    require(core, "pkt->isRouteDirect()")
    require(core, "onRawDataRecv(pkt)")
    raw_case = core.split("case PAYLOAD_TYPE_RAW_CUSTOM", 1)[1].split(
        "case PAYLOAD_TYPE_MULTIPART", 1
    )[0]
    if "sendFlood" in raw_case:
        raise AssertionError("RAW_CUSTOM dispatch must not flood")

    # The applier must remain valid Python and must not activate the unfinished
    # sender/receiver dispatcher integration.
    subprocess.run(["python", "-m", "py_compile", str(APPLIER)], cwd=REPO, check=True)
    apply = APPLIER.read_text(encoding="utf-8")
    for marker in ("WADAMESH_SHA", "MESHCORE_SHA", "MESH_OFFGRIDNL_V30=1", MESHCORE_SHA):
        require(apply, marker)
    if "v30TryEnqueueEmergencyRaw" in apply or "v30::v30ParseRaw" in apply:
        raise AssertionError("experimental V30 dispatcher path must stay disabled")
    if apply.count("pio_path.write_text") != 1:
        raise AssertionError("platformio.ini must be written once after all edits")

    # Execute the applier against a minimal V29-shaped checkout to catch
    # stale-buffer overwrites and verify that the overlay is copied.
    with tempfile.TemporaryDirectory(prefix="v30-applier-") as td:
        upstream = pathlib.Path(td) / "upstream"
        (upstream / "src").mkdir(parents=True)
        (upstream / "platformio.ini").write_text(
            "[env:LilyGo_TDeck_companion_radio_touch]\n"
            "  -D MESH_OFFGRIDNL_V29=1\n"
            "  +<ui-touch/*.c>\n"
            "lib_deps = https://github.com/ALLFATHER-BV/meshcomod.git#core-v1.17.4\n"
            "[env:LilyGo_TDeck_Pro_companion_radio_touch]\n",
            encoding="utf-8",
        )
        for name in ("MyMesh.h", "MyMesh.cpp", "main.cpp"):
            (upstream / "src" / name).write_text("// fixture\n", encoding="utf-8")
        v29 = (REPO / "v29/apply_v29.py").read_text()
        sender = v29[v29.index("bool MyMesh::v29SendEmergencyRaw("):]
        sender = sender[:sender.index("\n}")+2]
        (upstream / "src/MyMesh.cpp").write_text(sender)
        (upstream / "src/main.cpp").write_text(
            "#if defined(MESH_OFFGRIDNL_V26)\n// MeshOffGridNL V26 RF guard.\n"
            "static void v26RfMaintenance() {\n}\n#endif\n"
        )
        alerts = v29[v29.index("static void v29EmergencySafeCb"):v29.index("static void v29EmergencyPortalCb")]
        alerts += v29[v29.index("static void v29EmergencyFamilyCb"):v29.index("static lv_obj_t* v29EmergencyButton")]
        alerts += v29[v29.index("V29EmergencyFabric::Event ev;"):v29.index("snprintf(detail,")]
        ws = upstream / "src/helpers/esp32/WebSocketCompanionServer.cpp"
        ws.parent.mkdir(parents=True)
        ws.write_text((REPO / "v30/tests/browser_frames/term_fixture.inc").read_text() +
                      "\nvoid WebSocketCompanionServer::serviceMirror(WebMirror& m) {\n"
                      "  WsClientsLock _lk(_client_mtx);          // held for the whole (quick, non-blocking) pass\n}\n")
        for name in ("V29EmergencyPortal.h", "V29EmergencyPortal.cpp", "V29EmergencyFabric.cpp", "V29EmergencyFabric.h"):
            (ws.parent / name).write_bytes((REPO / "v29/overlay/src/helpers/esp32" / name).read_bytes())
        ui = upstream / "src/ui-touch/UITask.cpp"
        ui.parent.mkdir(parents=True)
        ui.write_text(alerts + "\n" + (REPO / "v30/patches/portal/callback_v29.inc").read_text() + "\n" +
                      (REPO / "v30/tests/channel_native_fixture.cpp").read_text() + "\n" +
                      '#include "UITask.h"\n' + (REPO / "v30/tests/test_guard_fixture.inc").read_text())
        for _ in range(2):
            subprocess.run(["python", str(APPLIER), str(upstream)], cwd=REPO, check=True)
        require((upstream / "src/MyMesh.cpp").read_text(), "sendZeroHop(pkt);")
        require(ui.read_text(), "Ontvangst onbevestigd.")
        require(ui.read_text(), "approvePending")
        require(ui.read_text(), "v30_direct_join::parseKey")
        require(ui.read_text(), "openThreadDetailByIdx(thread_idx, true)")
        require(ws.read_text(), "v29_emergency_portal.active()")
        require((ws.parent / "V29EmergencyPortal.cpp").read_text(), "executeApproved")
        require(ws.read_text(), "V30: no fragmented/reserved/unknown application frames.")
        pio = (upstream / "platformio.ini").read_text(encoding="utf-8")
        require(pio, "MESH_OFFGRIDNL_V29=1")
        require(pio, "MESH_OFFGRIDNL_V30=1")
        require(pio, MESHCORE_SHA)
        require(pio, "+<ui-touch/miniz/*.c>")
        require(ui.read_text(), "mountLegacyTilesWithoutFormat")
        if not (upstream / "src/helpers/esp32/V30EmergencyTransport.h").exists():
            raise AssertionError("V30 overlay helper was not copied")

    with tempfile.TemporaryDirectory(prefix="v30-transport-") as td:
        exe = pathlib.Path(td) / "transport"
        subprocess.run(
            [
                "c++",
                "-std=c++17",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(ADAPTER_CPP.parent),
                str(TEST_CPP),
                str(ADAPTER_CPP),
                "-o",
                str(exe),
            ],
            cwd=REPO,
            check=True,
        )
        subprocess.run([str(exe)], cwd=REPO, check=True)
    print("F1 transport corpus OK")


if __name__ == "__main__":
    main()
