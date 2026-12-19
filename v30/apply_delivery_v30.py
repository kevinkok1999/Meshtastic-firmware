"""Install V30's direct RAW handoff on the generated checkout only."""

from pathlib import Path


def replace(text, old, new):
    if text.count(new) == 1 and text.count(old) == 0:
        return text
    if text.count(old) != 1 or new in text:
        raise ValueError(f"V30 transport anchor changed: {old[:64]}")
    return text.replace(old, new, 1)


def apply(root):
    root = Path(root)
    mesh = root / "src/MyMesh.cpp"
    ui = root / "src/ui-touch/UITask.cpp"
    helper = root / "src/helpers/esp32"
    cpp = helper / "V29EmergencyFabric.cpp"
    header = helper / "V29EmergencyFabric.h"
    text = mesh.read_text()
    start = text.index("bool MyMesh::v29SendEmergencyRaw(")
    end = text.index("\n}", start)
    # Pinned MeshCore routes RAW_CUSTOM to onRawDataRecv only for direct frames.
    sender = replace(
        text[start:end], "sendFlood(pkt, 0, floodPathHashSize());", "sendZeroHop(pkt);"
    )
    text = text[:start] + sender + text[end:]
    labels = ui.read_text()
    for old, new in (
        ("Veilig-melding bewaard/verzonden naar %u noodcontact%s",
         "In wachtrij voor %u noodcontact%s. Ontvangst onbevestigd."),
        ("Lokale mesh-hulpvraag bewaard/verzonden. 112 is niet automatisch gebeld.",
         "Hulpvraag in wachtrij. Ontvangst onbevestigd. 112 is niet gebeld."),
        ("Geen noodcontacten ingesteld. Markeer eerst een contact als favoriet.",
         "Niet in wachtrij. Controleer favorieten en vrije ruimte."),
        ("Geen noodcontacten ingesteld. 112 is niet automatisch gebeld.",
         "Hulpvraag mislukt. Controleer favorieten en wachtrij. 112 is niet gebeld."),
        ("Favorieten zijn je V29-noodcontacten.", "Favorieten zijn je V30-noodcontacten."),
        ("Lokaal noodnetwerk actief - %u noodcontact%s - %u bericht%s bewaard",
         "V30 PRO RC1 - %u noodcontact%s - %u bericht%s in de wachtrij"),
        ("Noodcontact meldt:", "Afzender meldt:"),
    ):
        if old == "Noodcontact meldt:":
            if labels.count(old) == 4 and new not in labels:
                labels = labels.replace(old, new)
            elif old in labels or labels.count(new) != 4:
                raise ValueError("Check-in label mismatch")
        else:
            labels = replace(labels, old, new)

    # Contiguous signed message ID + full origin key. Keep the replay RAM budget.
    h = header.read_text()
    h = replace(h, "static constexpr uint16_t SEEN_CAP = 256;", """
    static constexpr size_t DEDUP_LEN = ID_LEN + PUB_KEY_SIZE;
    static_assert(MSG_ID_OFFSET + ID_LEN == ORIGIN_OFFSET, "ID / sender layout");
    static constexpr uint16_t SEEN_CAP = 4096 / DEDUP_LEN;""".strip())
    h = replace(h, "_seen[SEEN_CAP][ID_LEN]", "_seen[SEEN_CAP][DEDUP_LEN]")
    h = replace(h, "bool seenOrRemember(const uint8_t id[ID_LEN]);",
                "bool seenOrRemember(const uint8_t* id, bool remember);")
    h = replace(h, "findRecordById(const uint8_t id[ID_LEN])",
                "findRecordById(const uint8_t* id)")
    f = cpp.read_text()
    for old, new in (
        ("if (ttlMinutes && ageMinutes >= ttlMinutes) return false;",
         "if (!ttlMinutes || ageMinutes >= ttlMinutes) return false;"),
        ("findRecordById(const uint8_t id[ID_LEN])", "findRecordById(const uint8_t* id)"),
        ("wire + MSG_ID_OFFSET, id, ID_LEN)", "wire + MSG_ID_OFFSET, id, DEDUP_LEN)"),
        ("seenOrRemember(const uint8_t id[ID_LEN])", "seenOrRemember(const uint8_t* id, bool remember)"),
        ("memcmp(_seen[i], id, ID_LEN)", "memcmp(_seen[i], id, DEDUP_LEN)"),
        ("    memcpy(_seen[_seenNext], id, ID_LEN);",
         "    if (!remember) return false;\n    memcpy(_seen[_seenNext], id, DEDUP_LEN);"),
        ("    if (seenOrRemember(data + MSG_ID_OFFSET)) return true;",
         """    if (!_mesh || memcmp(data + ORIGIN_OFFSET, _mesh->getSelfPubKey(), PUB_KEY_SIZE) == 0)
        return true;
    if (seenOrRemember(data + MSG_ID_OFFSET, false)) return true;"""),
        ("        if (decryptForSelf(data, len, ev)) pushEvent(ev);",
         """        if (_eventCount < EVENT_CAP && decryptForSelf(data, len, ev)) {
            pushEvent(ev);
            seenOrRemember(data + MSG_ID_OFFSET, true);
        }"""),
        ("    queueWire(carried, len);",
         "    if (queueWire(carried, len)) seenOrRemember(data + MSG_ID_OFFSET, true);"),
        ("    const bool sent = _mesh->v29SendEmergencyRaw(wire, wireLen);",
         "    // The existing radio loop owns the first attempt as well as retries."),
        ("    return queued || sent;", "    return queued;"),
        ("r.wire[12 + b]", "r.wire[MSG_ID_OFFSET + b]"),
    ):
        f = replace(f, old, new)
    for path, content in ((mesh, text), (ui, labels), (cpp, f), (header, h)):
        if content != path.read_text():
            path.write_text(content)
