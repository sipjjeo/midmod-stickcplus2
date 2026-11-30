#include "midmod_storage.h"

MidModFile::MidModFile() = default;

MidModFile::MidModFile(fs::File file) : _f(std::move(file))
{
  if (_f) _name = _f.name();
}

bool MidModFile::open(const char *path, int flags)
{
  if (path == nullptr || path[0] == '\0') return false;
  close();
  _f = LittleFS.open(path, flags == O_RDWR ? "r+" : "r");
  if (_f) _name = _f.name();
  return (bool)_f;
}

void MidModFile::close()
{
  if (_f) _f.close();
  _f = fs::File();
}

int MidModFile::read()
{
  return _f ? _f.read() : -1;
}

size_t MidModFile::read(void *buffer, size_t length)
{
  if (!_f || buffer == nullptr) return 0u;
  return _f.read(static_cast<uint8_t *>(buffer), length);
}

size_t MidModFile::fgets(char *buffer, size_t size)
{
  if (buffer == nullptr || size == 0u) return 0u;
  size_t n = 0u;
  while (n + 1u < size) {
    int c = read();
    if (c < 0) break;
    buffer[n++] = (char)c;
    if (c == '\n') break;
  }
  buffer[n] = '\0';
  return n;
}

bool MidModFile::seekSet(uint32_t position)
{
  return _f ? _f.seek(position, fs::SeekSet) : false;
}

bool MidModFile::seekCur(int32_t offset)
{
  if (!_f) return false;
  uint32_t base = (uint32_t)_f.position();
  uint32_t target;
  if (offset < 0) {
    uint32_t back = (uint32_t)(-offset);
    target = back > base ? 0u : base - back;
  } else {
    target = base + (uint32_t)offset;
  }
  return _f.seek(target, fs::SeekSet);
}

uint32_t MidModFile::curPosition() const
{
  return _f ? (uint32_t)_f.position() : 0u;
}

uint32_t MidModFile::fileSize() const
{
  return _f ? (uint32_t)_f.size() : 0u;
}

int MidModFile::available()
{
  return _f ? _f.available() : 0;
}

int MidModFile::peek()
{
  return _f ? _f.peek() : -1;
}

bool MidModFile::isDirectory()
{
  return _f ? _f.isDirectory() : false;
}

const char *MidModFile::name() const
{
  return _name.c_str();
}

MidModFile MidModFile::openNextFile()
{
  if (!_f || !_f.isDirectory()) return MidModFile();
  return MidModFile(_f.openNextFile());
}

void MidModFile::rewindDirectory()
{
  if (_f && _f.isDirectory()) _f.rewindDirectory();
}

bool MidModFs::begin(bool formatOnFail)
{
  return LittleFS.begin(formatOnFail);
}

bool MidModFs::format()
{
  return LittleFS.format();
}

MidModFile MidModFs::open(const char *path, int flags)
{
  MidModFile f;
  f.open(path, flags);
  return f;
}

MidModFile MidModFs::openDir(const char *path)
{
  if (path == nullptr) return MidModFile();
  return MidModFile(LittleFS.open(path, "r"));
}

bool MidModFs::exists(const char *path)
{
  return path != nullptr && LittleFS.exists(path);
}

bool MidModFs::remove(const char *path)
{
  return path != nullptr && LittleFS.remove(path);
}

bool MidModFs::mkdir(const char *path)
{
  return path != nullptr && LittleFS.mkdir(path);
}

bool MidModFs::rmdir(const char *path)
{
  return path != nullptr && LittleFS.rmdir(path);
}

size_t MidModFs::usedBytes()
{
  return LittleFS.usedBytes();
}

size_t MidModFs::totalBytes()
{
  return LittleFS.totalBytes();
}
