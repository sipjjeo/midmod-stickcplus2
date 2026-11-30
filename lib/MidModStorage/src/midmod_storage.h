#ifndef MIDMOD_STORAGE_H
#define MIDMOD_STORAGE_H

// MidMod on M5StickC PLUS2 has no SD slot.  This adapter maps the small
// subset of the SdFat API that MD_MIDIFile / MidMod's SMF layer needs onto
// the ESP32 Arduino LittleFS partition, so the MIDI core stays untouched.

#include <Arduino.h>
#include <LittleFS.h>

#ifndef O_READ
#define O_READ 0
#endif
#ifndef O_WRITE
#define O_WRITE 1
#endif
#ifndef O_RDWR
#define O_RDWR 2
#endif

class MidModFile {
public:
  MidModFile();
  explicit MidModFile(fs::File file);
  // No destructor that calls close(): fs::File is a shared handle, and a
  // temporary copy's destructor would close the handle still held by the
  // caller (notably during directory iteration via openNextFile()).
  // fs::File releases the underlying file automatically on last destruction.

  bool open(const char *path, int flags = O_READ);
  void close();

  int read();
  size_t read(void *buffer, size_t length);
  size_t fgets(char *buffer, size_t size);

  bool seekSet(uint32_t position);
  bool seekCur(int32_t offset);
  uint32_t curPosition() const;
  uint32_t fileSize() const;
  size_t size() const { return (size_t)fileSize(); }
  int available();
  int peek();

  bool isDirectory();
  const char *name() const;
  MidModFile openNextFile();
  void rewindDirectory();

  explicit operator bool() const { return _f.operator bool(); }

private:
  fs::File _f;
  String _name;
};

class MidModFs {
public:
  static bool begin(bool formatOnFail = true);
  static bool format();

  static MidModFile open(const char *path, int flags = O_READ);
  static MidModFile openDir(const char *path);
  static bool exists(const char *path);
  static bool remove(const char *path);
  static bool mkdir(const char *path);
  static bool rmdir(const char *path);

  // MD_MIDIFile::setFileFolder() calls these; LittleFS has no drive/volume
  // concept, so they are harmless no-ops for the single-root filesystem.
  static bool chdir(const char *path) { return path != nullptr; }
  static bool chvol() { return true; }

  static size_t usedBytes();
  static size_t totalBytes();
  static size_t freeBytes() { return totalBytes() - usedBytes(); }
};

#endif // MIDMOD_STORAGE_H
