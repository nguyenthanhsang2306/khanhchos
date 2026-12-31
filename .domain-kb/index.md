# Domain Knowledge Index

- **Updated (UTC):** `2026-12-30T20:55:44Z`
- **Index Schema:** `2.2.0` | **Retrieval Backend:** `sqlite-fts5`
- **Indexed Chunks:** `34` across `9` file(s)

## Indexed Sections

| File | Chunks | Types | Source Roles | Source IDs | Epistemic Tags |
|---|---:|---|---|---|---|
| `common-errors.md` | 6 | troubleshooting | PRIMARY_USER_MATERIAL, UNVERIFIED | SRC-02 | — |
| `conflicts.md` | 4 | limitation | PRIMARY_USER_MATERIAL, UNVERIFIED | SRC-01, SRC-02, SRC-04, SRC-05, SRC-06 | — |
| `glossary.md` | 1 | definition | UNVERIFIED | — | — |
| `source-registry.json` | 6 | source_metadata | PRIMARY_USER_MATERIAL | SRC-01, SRC-02, SRC-03, SRC-04, SRC-05, SRC-06 | — |
| `topics/arduino-esp32-lessons.md` | 3 | concept | PRIMARY_USER_MATERIAL, UNVERIFIED | SRC-01 | [PRIMARY MATERIAL] |
| `topics/audio-camera-roadmap.md` | 5 | project_state | PRIMARY_USER_MATERIAL, UNVERIFIED | SRC-01, SRC-02 | — |
| `topics/electrical-battery-safety.md` | 3 | concept, limitation | PRIMARY_USER_MATERIAL | SRC-01, SRC-02 | [CONFLICT], [PRIMARY MATERIAL] |
| `topics/esp32-s3-pcb-v1695-pinout.md` | 4 | concept | PRIMARY_USER_MATERIAL | SRC-01, SRC-02, SRC-03, SRC-04 | [CONFLICT], [PRIMARY MATERIAL] |
| `topics/st7789-bringup.md` | 2 | concept | PRIMARY_USER_MATERIAL | SRC-01, SRC-04, SRC-05, SRC-06 | [PRIMARY MATERIAL] |

<!-- DOMAIN-MAPS:START -->
## 2. Concept Dependency Graph & Prerequisite Map

```mermaid
flowchart LR
    BOARD["esp32-s3-pcb-v1695-pinout"] --> SAFE["electrical-battery-safety"]
    BOARD --> IDE["arduino-esp32-lessons"]
    SAFE --> DISP["st7789-bringup"]
    IDE --> DISP
    DISP --> AUDIO["audio-camera-roadmap"]
    SAFE --> AUDIO
```

| Topic | Prerequisites | Knowledge Category | Maturity / Status |
|---|---|---|---|
| `esp32-s3-pcb-v1695-pinout` | `None` | `Implementation` | `[VERIFIED FACT]` (`SRC-01`, `SRC-03`) |
| `electrical-battery-safety` | `esp32-s3-pcb-v1695-pinout` | `Limitations` | `[PROJECT POLICY]` / `GAP-01` active |
| `arduino-esp32-lessons` | `esp32-s3-pcb-v1695-pinout` | `Troubleshooting` | `[VERIFIED FACT]` (`SRC-01`) |
| `st7789-bringup` | `electrical-battery-safety, arduino-esp32-lessons` | `Experimental procedures` | `[VERIFIED FACT]` (`HARDWARE_VERIFIED` Step 3) |
| `audio-camera-roadmap` | `st7789-bringup, electrical-battery-safety` | `Implementation` | `[DOCUMENTED REQUIREMENT]` (`DESIGN_ONLY` Steps 4–9) |

## 3. Topic-to-Source Mapping

| Topic | Source IDs | Source Role | Primary Class | Verification Status |
|---|---|---|---|---|
| `esp32-s3-pcb-v1695-pinout` | `SRC-01`, `SRC-02`, `SRC-03`, `SRC-04` | `PRIMARY_USER_MATERIAL` | `PRIMARY_SOURCE` | `LOCAL_VERIFIED` (`SRC-02`: `CONFLICTING`) |
| `electrical-battery-safety` | `SRC-01`, `SRC-02` | `PRIMARY_USER_MATERIAL` | `PRIMARY_SOURCE` | `LOCAL_VERIFIED` (`SRC-02`: `SAFETY_OVERRIDE_REQUIRED`) |
| `st7789-bringup` | `SRC-01`, `SRC-04`, `SRC-05`, `SRC-06` | `PRIMARY_USER_MATERIAL` | `PRIMARY_SOURCE` | `LOCAL_VERIFIED` |
| `audio-camera-roadmap` | `SRC-01`, `SRC-02` | `PRIMARY_USER_MATERIAL` | `PRIMARY_SOURCE` | `LOCAL_VERIFIED` (`SRC-02`: `CONFLICTING`) |
| `arduino-esp32-lessons` | `SRC-01` | `PRIMARY_USER_MATERIAL` | `PRIMARY_SOURCE` | `LOCAL_VERIFIED` |

## 4. Topic-to-Skill Mapping

| Topic | Project-Local Skill | Role |
|---|---|---|
| `esp32-s3-pcb-v1695-pinout` | `esp32-firmware`, `embedded-bringup` | Pin allocation & bring-up triage |
| `electrical-battery-safety` | `embedded-bringup` | Power-rail & battery safety gate |
| `st7789-bringup` | `esp32-firmware`, `embedded-bringup` | SPI2 display diagnostics & PSRAM buffering |
| `audio-camera-roadmap` | `esp32-firmware`, `sim-to-real-edge-ai` | I2S audio, OV2640 camera, Xiaozhi & Edge AI |
| `arduino-esp32-lessons` | `esp32-firmware`, `plan-first-debugger` | FQBN pinning & compile/boot diagnostics |
<!-- DOMAIN-MAPS:END -->

## Retrieval Commands

```text
python -B ./scripts/build_knowledge_index.py search --project-root . --query "<term>" --limit 5 --format compact
python -B ./scripts/build_knowledge_index.py fetch --project-root . --chunk-id "<id>" --format compact
```

<!-- USER-NOTES:START -->
## 6. User Notes (Preserved Across Rebuilds)

Workspace initialized on branch `esp32-s3-n16r8` (ahead 1 commit `ff8baec`). USB-only hold remains active until Step 9 safety datasheets are supplied.
<!-- USER-NOTES:END -->
