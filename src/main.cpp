// MidMod for M5StickC PLUS2 - Modifiable MIDI Module
// Host layer: 240x135 landscape UI, A/B/PWR gesture mapping, LittleFS storage.
// The MIDI core (MidiEngine / Gs2SamProcessor / SmfPlayback) is unchanged.

#include <Arduino.h>
#include <cstring>
#include <cctype>
#include <strings.h>
#include <M5Unified.h>
#include <M5UnitSynth.h>
#include "midmod_storage.h"

#include <midi_engine.h>
#include <gs2sam_profile_csv.h>
#include <gs2sam_processor.h>

#include "smf/smf_playback.h"
#include "smf/smf_playback_api.h"
#include "smf/smf_probe.h"
#include "ui/plus2_ui.h"
#include "input/plus2_input.h"

#ifndef MIDMOD_VERSION
#define MIDMOD_VERSION "0.2.0-plus2"
#endif

static constexpr uint8_t SYNTH_VOLUME_DEFAULT = 32;
static constexpr uint8_t SYNTH_VOLUME_STEP = 8;
static constexpr uint8_t BUILTIN_RHYTHM_VOLUME_PERCENT = 88;

#ifndef MIDMOD_SYNTH_RX_PIN
#define MIDMOD_SYNTH_RX_PIN 33 // HY2.0-4P G33
#endif
#ifndef MIDMOD_SYNTH_TX_PIN
#define MIDMOD_SYNTH_TX_PIN 32 // HY2.0-4P G32
#endif

static constexpr int DISPMAX = 7;
// File list lives in PSRAM when available (512 entries); otherwise fall back
// to a small internal-RAM array so the firmware still builds/runs on boards
// without PSRAM.  Each FileEntry is 260B.
static constexpr int LISTMAX_PSRAM = 512;
static constexpr int LISTMAX_INTERNAL = 64;
static constexpr int PATHMAX = 256;
static constexpr int DIRMAX = 10;
static constexpr uint8_t TYPE_UDIR = 0;
static constexpr uint8_t TYPE_SDIR = 1;
static constexpr uint8_t TYPE_SMF = 2;

struct FileEntry {
  char filename[PATHMAX];
  uint8_t type;
};

M5UnitSynth synth;
MidModFs MIDFS;
midi_engine_t g_midi;
gs2sam_processor_t g_gs2sam_processor;
SmfPlayback g_player;
SmfPlaybackApi g_playback_api_adapter;

static FileEntry filelistFallback[LISTMAX_INTERNAL];
static FileEntry *filelist = filelistFallback;
static int listmax = LISTMAX_INTERNAL;
static int filenum = 0;
static int dirnum = 0;
static char cdir[PATHMAX] = "/";
static char dirs[DIRMAX][PATHMAX] = {"/"};
static int sel = 0;
static int disp = 0;
static bool playAll = false;
static bool nextRequested = false;
static bool prevRequested = false;
static bool stopRequested = false;
static bool loopFlag = false;
static bool helpVisible = false;
static bool volumeMode = false;

// ---- SAM2695 UART transport --------------------------------------------------
static void midmodInitSynthUart(int rxPin, int txPin)
{
  synth.begin(&Serial2, UNIT_SYNTH_BAUD, rxPin, txPin);
  Serial.printf("[MIDI OUT] SAM2695 UART RX=%d TX=%d baud=%u\n",
                rxPin, txPin, (unsigned)UNIT_SYNTH_BAUD);
}

static void midiWrite(void *, const uint8_t *bytes, size_t len)
{
  if (bytes != nullptr && len != 0u) Serial2.write(bytes, len);
}

static void midiSetVolume(void *, uint8_t volume)
{
  synth.setMasterVolume(volume);
  Serial.printf("[VOL] SAM2695 master=%u/127\n", (unsigned)volume);
}

static void changeVolume(int delta)
{
  int v = (int)midi_engine_get_master_volume(&g_midi) + delta;
  if (v < 0) v = 0;
  if (v > 127) v = 127;
  midi_engine_set_master_volume(&g_midi, (uint8_t)v);
}

// ---- Single-CSV GS source profiles -----------------------------------------
static gs2sam_csv_profile_t g_profile_active;
static gs2sam_csv_profile_t g_profile_staging;
static bool g_profile_from_csv = false;
static constexpr size_t PROFILE_MAX = 16;
static constexpr size_t PROFILE_PATH_MAX = 96;
static char g_profile_paths[PROFILE_MAX][PROFILE_PATH_MAX];
static size_t g_profile_count = 0;
static size_t g_profile_index = 0;

static bool hasCsvExtension(const char *name)
{
  if (name == nullptr) return false;
  const char *ext = strrchr(name, '.');
  return ext != nullptr && strlen(ext) == 4u &&
         tolower((unsigned char)ext[1]) == 'c' &&
         tolower((unsigned char)ext[2]) == 's' &&
         tolower((unsigned char)ext[3]) == 'v';
}

static void sortProfilePaths()
{
  for (size_t i = 0; i < g_profile_count; ++i)
    for (size_t j = i + 1; j < g_profile_count; ++j)
      if (strcasecmp(g_profile_paths[i], g_profile_paths[j]) > 0) {
        char tmp[PROFILE_PATH_MAX];
        memcpy(tmp, g_profile_paths[i], sizeof(tmp));
        memcpy(g_profile_paths[i], g_profile_paths[j], PROFILE_PATH_MAX);
        memcpy(g_profile_paths[j], tmp, PROFILE_PATH_MAX);
      }
}

static void scanProfileCsvFiles()
{
  g_profile_count = 0;
  MidModFile root = MIDFS.openDir("/");
  if (!root || !root.isDirectory()) return;
  MidModFile file = root.openNextFile();
  while (file && g_profile_count < PROFILE_MAX) {
    if (!file.isDirectory() && hasCsvExtension(file.name())) {
      snprintf(g_profile_paths[g_profile_count], PROFILE_PATH_MAX, "/%.*s",
               (int)(PROFILE_PATH_MAX - 2u), file.name());
      ++g_profile_count;
    }
    file = root.openNextFile();
  }
  for (size_t i = 0; i < g_profile_count; ++i)
    Serial.printf("[PROFILE] found[%u]=%s\n", (unsigned)i, g_profile_paths[i]);
  Serial.printf("[PROFILE] CSV file count=%u\n", (unsigned)g_profile_count);
  sortProfilePaths();
}

static bool readProfileLine(MidModFile &file, char *buf, size_t cap, bool &overflow)
{
  size_t n = 0; bool got = false; overflow = false;
  while (file.available()) {
    const int c = file.read();
    if (c < 0) break;
    got = true;
    if (c == '\n') break;
    if (c == '\r') continue;
    if (n + 1u < cap) buf[n++] = (char)c; else overflow = true;
  }
  if (cap != 0u) buf[n] = '\0';
  return got;
}

static const char *activeProfileLabel()
{
  if (!g_profile_from_csv) return "SC-55mkII / GS";
  if (g_profile_active.comment[0] != '\0') return g_profile_active.comment;
  if (g_profile_active.name[0] != '\0') return g_profile_active.name;
  return "GS2SAM CSV";
}

static bool loadCsvProfileFile(const char *path)
{
  MidModFile file = MIDFS.open(path);
  if (!file) return false;
  gs2sam_csv_profile_init(&g_profile_staging);
  char line[320]; uint32_t lineNo = 0; bool overflow = false;
  while (readProfileLine(file, line, sizeof(line), overflow)) {
    ++lineNo;
    if (overflow) return false;
    (void)gs2sam_csv_profile_parse_line(&g_profile_staging, line, lineNo);
  }
  if (g_profile_staging.errors != 0u || g_profile_staging.signature_seen == 0u) {
    Serial.printf("[PROFILE] reject %s errors=%u signature=%u lines=%u\n",
                  path, (unsigned)g_profile_staging.errors,
                  (unsigned)g_profile_staging.signature_seen, (unsigned)lineNo);
    return false;
  }
  g_profile_active = g_profile_staging;
  g_profile_from_csv = true;
  gs2sam_processor_apply_csv(&g_gs2sam_processor, &g_profile_active);
  midi_engine_set_profile_label(&g_midi, activeProfileLabel());
  Serial.printf("[PROFILE] loaded %s (%s)\n", path, activeProfileLabel());
  return true;
}

static void activateBuiltinProfile()
{
  g_profile_from_csv = false;
  gs2sam_processor_apply_sc55mk2(&g_gs2sam_processor, BUILTIN_RHYTHM_VOLUME_PERCENT);
  midi_engine_set_profile_label(&g_midi, "SC-55mkII / GS");
  Serial.println("[PROFILE] built-in SC-55mkII fallback");
}

static bool activateProfileIndex(size_t index)
{
  if (index >= g_profile_count || !loadCsvProfileFile(g_profile_paths[index])) return false;
  g_profile_index = index;
  return true;
}

static void activateInitialProfile()
{
  scanProfileCsvFiles();
  for (size_t i = 0; i < g_profile_count; ++i) {
    if (strcasecmp(g_profile_paths[i], "/sc55mk2.csv") == 0) {
      if (activateProfileIndex(i)) return;
      break;
    }
  }
  activateBuiltinProfile();
}

static void cycleProfile()
{
  if (g_profile_count == 0u) return;
  const size_t start = g_profile_from_csv ? g_profile_index : g_profile_count - 1u;
  for (size_t step = 1; step <= g_profile_count; ++step) {
    const size_t next = (start + step) % g_profile_count;
    if (activateProfileIndex(next)) return;
  }
}

// ---- File browser model -----------------------------------------------------
static bool isMidiFile(const char *fileName)
{
  const char *ext = strrchr(fileName, '.');
  return ext != nullptr && strcasecmp(ext, ".mid") == 0;
}

static int makeFileList()
{
  int i = 0;
  MidModFile root = MIDFS.openDir(cdir);
  if (!root || !root.isDirectory()) return 0;
  memset(filelist, 0, sizeof(FileEntry) * (size_t)listmax);
  if (dirnum > 0) {
    strncpy(filelist[i].filename, "..", PATHMAX - 1);
    filelist[i++].type = TYPE_UDIR;
  }
  MidModFile file = root.openNextFile();
  while (file && i < listmax) {
    if (file.isDirectory()) {
      strncpy(filelist[i].filename, file.name(), PATHMAX - 1);
      filelist[i++].type = TYPE_SDIR;
    } else if (isMidiFile(file.name())) {
      strncpy(filelist[i].filename, file.name(), PATHMAX - 1);
      filelist[i++].type = TYPE_SMF;
    }
    file = root.openNextFile();
  }
  return i;
}

static void pathForIndex(int index, char out[PATHMAX])
{
  if (index < 0 || index >= filenum) { out[0] = '\0'; return; }
  if (strcmp(cdir, "/") == 0)
    snprintf(out, PATHMAX, "/%.*s", PATHMAX - 2, filelist[index].filename);
  else
    snprintf(out, PATHMAX, "%.*s/%.*s", PATHMAX / 2 - 2, cdir,
             PATHMAX / 2 - 2, filelist[index].filename);
}

static void drawBrowser()
{
  UiFileRow rows[DISPMAX]{};
  const int visible = (filenum - disp) < DISPMAX ? (filenum - disp) : DISPMAX;
  for (int i = 0; i < visible; ++i) {
    rows[i].name = filelist[disp + i].filename;
    rows[i].kind = filelist[disp + i].type;
  }

  SmfProbeInfo info{};
  if (sel >= 0 && sel < filenum && filelist[sel].type == TYPE_SMF) {
    char path[PATHMAX]; pathForIndex(sel, path);
    (void)smfProbeFile(MIDFS, path, info);
  }

  UiBrowserModel model{};
  model.profile = activeProfileLabel();
  model.folder = cdir;
  model.rows = rows;
  model.row_count = visible > 0 ? (size_t)visible : 0u;
  model.selected = sel >= disp ? (size_t)(sel - disp) : 0u;
  model.volume = midi_engine_get_master_volume(&g_midi);
  model.loop = loopFlag;
  model.selected_duration_ms = info.valid ? info.total_ms : 0u;
  model.selected_tracks = info.valid ? (uint8_t)info.tracks : 0u;
  plus2UiDrawBrowser(model);
}

static void normalizeSelection()
{
  if (filenum <= 0) { sel = disp = 0; return; }
  if (sel < 0) sel = 0;
  if (sel >= filenum) sel = filenum - 1;
  if (sel < disp) disp = sel;
  if (sel >= disp + DISPMAX) disp = sel - DISPMAX + 1;
  if (disp < 0) disp = 0;
}

static bool enterOrBuildPath(int index, char out[PATHMAX])
{
  if (index < 0 || index >= filenum) return false;
  if (filelist[index].type == TYPE_SMF) { pathForIndex(index, out); return true; }
  if (filelist[index].type == TYPE_UDIR) {
    if (dirnum > 0) --dirnum;
    strncpy(cdir, dirs[dirnum], PATHMAX - 1); cdir[PATHMAX - 1] = '\0';
  } else if (filelist[index].type == TYPE_SDIR && dirnum < DIRMAX - 1) {
    ++dirnum;
    if (strcmp(cdir, "/") == 0)
      snprintf(dirs[dirnum], PATHMAX, "/%.*s", PATHMAX - 2, filelist[index].filename);
    else
      snprintf(dirs[dirnum], PATHMAX, "%.*s/%.*s", PATHMAX / 2 - 2, cdir,
               PATHMAX / 2 - 2, filelist[index].filename);
    strncpy(cdir, dirs[dirnum], PATHMAX - 1); cdir[PATHMAX - 1] = '\0';
  }
  sel = disp = 0;
  filenum = makeFileList();
  normalizeSelection();
  drawBrowser();
  return false;
}

static void goParentDirectory()
{
  if (dirnum <= 0) return;
  --dirnum;
  strncpy(cdir, dirs[dirnum], PATHMAX - 1);
  cdir[PATHMAX - 1] = '\0';
  sel = disp = 0;
  filenum = makeFileList();
  normalizeSelection();
  drawBrowser();
}

static int nextMidiIndex(int from)
{
  for (int i = from + 1; i < filenum; ++i) if (filelist[i].type == TYPE_SMF) return i;
  return -1;
}

static int prevMidiIndex(int from)
{
  for (int i = from - 1; i >= 0; --i) if (filelist[i].type == TYPE_SMF) return i;
  return -1;
}

static int firstMidiIndex()
{
  for (int i = 0; i < filenum; ++i) if (filelist[i].type == TYPE_SMF) return i;
  return -1;
}

static void printStats()
{
  const gs2sam_stats_t *st = gs2sam_processor_stats(&g_gs2sam_processor);
  if (st == nullptr) return;
  Serial.printf("[GS2SAM] in=%lu out=%lu native=%lu exact=%lu approx=%lu unsupported=%lu resync=%lu\n",
    (unsigned long)st->bytes_in, (unsigned long)st->bytes_out,
    (unsigned long)st->native_pass, (unsigned long)st->exact_translate,
    (unsigned long)st->approximated, (unsigned long)st->unsupported,
    (unsigned long)g_player.sysexResyncs());
}

static bool startSelected()
{
  char path[PATHMAX];
  if (!enterOrBuildPath(sel, path)) return false;
  const int err = g_player.load(path);
  if (err != MD_MIDIFile::E_OK) {
    Serial.printf("[SMF] load error %d: %s\n", err, path);
    plus2UiDrawMessage("SMF ERROR", "load failed");
    delay(700);
    drawBrowser();
    return false;
  }
  g_player.setLoop(loopFlag);
  Serial.printf("[SMF] play %s\n", path);
  return true;
}

// ---- Button event dispatch --------------------------------------------------
static void showHelp(bool playback)
{
  plus2UiDrawHelp(playback, activeProfileLabel(),
                  midi_engine_get_master_volume(&g_midi), loopFlag);
}

static void handleBrowserInput(Plus2InputEvent ev, bool &startPlayback)
{
  switch (ev) {
    case INPUT_A_CLICK:
      playAll = false;
      startPlayback = startSelected();
      break;
    case INPUT_A_DOUBLE: {
      playAll = true;
      loopFlag = false;
      midi_engine_set_loop(&g_midi, 0);
      int i = (sel >= 0 && sel < filenum && filelist[sel].type == TYPE_SMF) ? sel : firstMidiIndex();
      if (i >= 0) { sel = i; normalizeSelection(); startPlayback = startSelected(); }
      break;
    }
    case INPUT_A_HOLD:
      helpVisible = !helpVisible;
      if (helpVisible) showHelp(false); else drawBrowser();
      break;
    case INPUT_B_CLICK:
      ++sel; normalizeSelection(); drawBrowser();
      break;
    case INPUT_B_DOUBLE:
      --sel; normalizeSelection(); drawBrowser();
      break;
    case INPUT_B_HOLD:
      sel += DISPMAX; normalizeSelection(); drawBrowser();
      break;
    case INPUT_AB_CLICK:
      sel -= DISPMAX; normalizeSelection(); drawBrowser();
      break;
    case INPUT_AB_HOLD:
      cycleProfile(); drawBrowser();
      break;
    case INPUT_PWR_CLICK:
      if (dirnum > 0) goParentDirectory();
      break;
    case INPUT_PWR_HOLD:
      volumeMode = true;
      plus2VolumeInputReset();
      plus2UiDrawVolume(midi_engine_get_master_volume(&g_midi), false);
      break;
    default:
      break;
  }
}

static void handlePlaybackInput(Plus2InputEvent ev)
{
  const mplay_api_t *api = g_playback_api_adapter.api();
  switch (ev) {
    case INPUT_A_CLICK:
      (void)mplay_send_command(api, MPLAY_CMD_PLAY_PAUSE, 0);
      break;
    case INPUT_A_DOUBLE:
      (void)mplay_send_command(api, MPLAY_CMD_NEXT, 0);
      break;
    case INPUT_A_HOLD:
      helpVisible = !helpVisible;
      if (helpVisible) showHelp(true);
      break;
    case INPUT_B_CLICK:
      (void)mplay_send_command(api, MPLAY_CMD_RESTART, 0);
      break;
    case INPUT_B_DOUBLE:
      prevRequested = true;
      break;
    case INPUT_B_HOLD:
      (void)mplay_send_command(api, MPLAY_CMD_STOP, 0);
      break;
    case INPUT_AB_CLICK:
      loopFlag = !loopFlag;
      (void)mplay_send_command(api, MPLAY_CMD_SET_LOOP, loopFlag ? 1 : 0);
      break;
    case INPUT_AB_HOLD:
      cycleProfile();
      break;
    case INPUT_PWR_CLICK:
      (void)mplay_send_command(api, MPLAY_CMD_STOP, 0);
      break;
    case INPUT_PWR_HOLD:
      volumeMode = true;
      plus2VolumeInputReset();
      plus2UiDrawVolume(midi_engine_get_master_volume(&g_midi), true);
      break;
    default:
      break;
  }
}

static void handleVolumeInput(Plus2VolumeEvent ev, bool playback)
{
  switch (ev) {
    case VOLUME_INPUT_UP:
      changeVolume(SYNTH_VOLUME_STEP);
      plus2UiDrawVolume(midi_engine_get_master_volume(&g_midi), playback);
      break;
    case VOLUME_INPUT_DOWN:
      changeVolume(-SYNTH_VOLUME_STEP);
      plus2UiDrawVolume(midi_engine_get_master_volume(&g_midi), playback);
      break;
    case VOLUME_INPUT_EXIT:
      volumeMode = false;
      if (!playback) drawBrowser();
      // In playback the regular 20 FPS refresh restores the player view.
      break;
    default:
      break;
  }
}

void setup()
{
  auto cfg = M5.config();
  M5.begin(cfg);
  Serial.begin(115200);
  Serial.println();
  Serial.printf("MidMod %s - Modifiable MIDI Module (M5StickC PLUS2)\n", MIDMOD_VERSION);
  Serial.printf("[PSRAM] found=%d free=%u bytes\n", psramFound() ? 1 : 0,
                (unsigned)ESP.getFreePsram());

  if (psramFound()) {
    // ps_malloc() uses MALLOC_CAP_SPIRAM; the browser's 512-entry table
    // (about 133 KB) goes to external RAM instead of internal DRAM.
    FileEntry *external = (FileEntry *)ps_malloc(sizeof(FileEntry) * LISTMAX_PSRAM);
    if (external != nullptr) {
      filelist = external;
      listmax = LISTMAX_PSRAM;
      Serial.printf("[PSRAM] filelist %d entries in external RAM\n", listmax);
    }
  }

  if (!MIDFS.begin(true)) {
    Serial.println("ERROR: LittleFS init failed (trying format)");
    if (!MIDFS.format() || !MIDFS.begin(true)) {
      plus2UiBegin();
      plus2UiDrawMessage("FS ERROR", "LittleFS init failed");
      while (true) { M5.update(); delay(100); }
    }
  }
  Serial.printf("[FS] LittleFS %u bytes used / %u bytes total\n",
                (unsigned)MIDFS.usedBytes(), (unsigned)MIDFS.totalBytes());

  midmodInitSynthUart(MIDMOD_SYNTH_RX_PIN, MIDMOD_SYNTH_TX_PIN);
  midi_engine_backend_t backend{midiWrite, midiSetVolume, nullptr};
  midi_engine_init(&g_midi, &backend, SYNTH_VOLUME_DEFAULT);
  gs2sam_processor_init_sc55mk2(&g_gs2sam_processor, &g_midi, BUILTIN_RHYTHM_VOLUME_PERCENT);
  midi_processor_t proc = gs2sam_processor_interface(&g_gs2sam_processor);
  midi_engine_set_processor(&g_midi, &proc);
  midi_engine_set_profile_label(&g_midi, "SC-55mkII / GS");
  activateInitialProfile();
  g_player.begin(&MIDFS, &g_midi);
  g_playback_api_adapter.begin(&g_player, &g_midi, &loopFlag, &nextRequested, &stopRequested);
  plus2UiBegin();
  plus2InputBegin();

  strncpy(dirs[0], "/", PATHMAX - 1);
  filenum = makeFileList();
  normalizeSelection();
  drawBrowser();
  Serial.printf("READY profile=%s volume=%u\n", activeProfileLabel(),
                (unsigned)midi_engine_get_master_volume(&g_midi));
}

void loop()
{
  static bool playing = false;
  static uint32_t lastMs = (uint32_t)millis();
  static uint32_t lastUiMs = 0;

  const uint32_t now = (uint32_t)millis();
  midi_engine_tick(&g_midi, now - lastMs);
  lastMs = now;

  M5.update();
  const Plus2InputEvent ev = plus2InputUpdate();

  if (!playing) {
    bool start = false;
    if (volumeMode) {
      // Dedicated immediate input: release fires at once, holding auto-repeats.
      handleVolumeInput(plus2VolumeInputUpdate(), false);
    } else if (ev != INPUT_NONE) {
      if (helpVisible) {
        // Any button closes the guide.
        helpVisible = false;
        drawBrowser();
      } else {
        handleBrowserInput(ev, start);
      }
    }
    if (start) {
      playing = true;
      nextRequested = prevRequested = stopRequested = false;
      helpVisible = volumeMode = false;
      lastUiMs = 0;
    }
    delay(1);
    return;
  }

  if (volumeMode) {
    // Dedicated immediate input: release fires at once, holding auto-repeats.
    handleVolumeInput(plus2VolumeInputUpdate(), true);
  } else if (ev != INPUT_NONE) {
    if (helpVisible) {
      // A hold (or any key) closes the guide and returns to playback view.
      helpVisible = false;
      mplay_snapshot_t snap{};
      if (mplay_get_snapshot(g_playback_api_adapter.api(), &snap) == MPLAY_OK)
        plus2UiDrawPlayback(snap);
    } else {
      handlePlaybackInput(ev);
    }
  }

  SmfPlayback::PollResult r = g_player.poll();
  if (!helpVisible && !volumeMode && now - lastUiMs >= 50u) {
    mplay_snapshot_t snap{};
    if (mplay_get_snapshot(g_playback_api_adapter.api(), &snap) == MPLAY_OK)
      plus2UiDrawPlayback(snap);
    lastUiMs = now;
  }

  const bool ended = (r == SmfPlayback::ENDED);
  if (stopRequested || nextRequested || prevRequested || ended) {
    g_player.stop();
    printStats();
    const bool advance = nextRequested || prevRequested || playAll;
    stopRequested = nextRequested = false;
    if (advance) {
      int ni = prevRequested ? prevMidiIndex(sel) : nextMidiIndex(sel);
      prevRequested = false;
      if (ni < 0 && playAll) ni = firstMidiIndex();
      if (ni >= 0) {
        sel = ni; normalizeSelection();
        if (startSelected()) { lastUiMs = 0; delay(1); return; }
      }
    }
    playAll = false;
    playing = false;
    helpVisible = volumeMode = false;
    drawBrowser();
  }
  delay(1);
}
