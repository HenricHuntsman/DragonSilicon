"""Bounded guest-only anonymous page memory for the Moonstone reference process.

Not a native sandbox or a host memory mapping implementation. Fixed synthetic
arenas, no file mappings, no fixed-address replacement, and no executable
anonymous memory. The ELF/stack/bootstrap mappings stay separately owned.
"""
from __future__ import annotations

from dataclasses import dataclass

from moonstone_lab import ElfError, PF_W, PF_X, require
from moonstone_loader import PAGE, PF_R, round_up

HEAP_BASE = 0x20000000
HEAP_END = HEAP_BASE + 16 * 1024**2
MAP_BASE = 0x30000000
MAP_END = MAP_BASE + 32 * 1024**2
MAX_PAGES = 32 * 1024**2 // PAGE
MAX_ACCESS = 1024**2
PROT_NONE, PROT_READ, PROT_WRITE, PROT_EXEC = 0, 1, 2, 4
MAP_PRIVATE_ANONYMOUS = 0x22
MASK64 = (1 << 64) - 1
EINVAL, ENOMEM, EPERM = 22, 12, 1


@dataclass
class Page:
    flags: int
    data: bytearray
    owner: str


def guest_permissions(prot):
    require(type(prot) is int and prot >= 0 and prot & ~(PROT_READ | PROT_WRITE) == 0,
            "anonymous protection must be non-executable READ/WRITE/NONE")
    return (PF_R if prot & PROT_READ else 0) | (PF_W if prot & PROT_WRITE else 0)


class ReferenceMemory:
    def __init__(self, image):
        for region in image.regions:
            for lo, hi in ((HEAP_BASE - PAGE, HEAP_END + PAGE), (MAP_BASE - PAGE, MAP_END + PAGE)):
                require(region.end <= lo or region.address >= hi, "ELF/bootstrap region conflicts with dynamic arena")
        self.image = image
        self.pages: dict[int, Page] = {}
        self.heap_break = HEAP_BASE

    @property
    def regions(self):
        # Existing reference image regions, not native pointers.
        return self.image.regions

    @property
    def entry(self):
        return self.image.entry

    @property
    def bias(self):
        return self.image.bias

    def locate(self, *args, **kwargs):
        # ELF/bootstrap metadata only; use read/write for anonymous pages.
        return self.image.locate(*args, **kwargs)

    @staticmethod
    def _arena(address):
        return HEAP_BASE <= address < HEAP_END or MAP_BASE <= address < MAP_END

    @staticmethod
    def _span(address, size):
        require(type(address) is int and type(size) is int and
                0 <= address <= MASK64 and 0 < size <= MAX_ACCESS and address + size <= MASK64 + 1,
                "invalid reference access bounds")
        end = address + size
        while address < end:
            base = address & -PAGE
            n = min(end - address, PAGE - (address - base))
            yield base, address - base, n
            address += n

    def _pieces(self, address, size, permission):
        pieces = []
        for base, offset, count in self._span(address, size):
            page = self.pages.get(base)
            require(page is not None and page.flags & permission == permission,
                    "unmapped or protected anonymous page")
            pieces.append((page, offset, count))
        return pieces

    def read(self, address, size, flags=PF_R, file_backed=False):
        if not self._arena(address):
            return self.image.read(address, size, flags, file_backed)
        require(not file_backed and not flags & PF_X, "anonymous pages cannot provide executable/file-backed bytes")
        return b"".join(bytes(p.data[o:o+n]) for p, o, n in self._pieces(address, size, flags))

    def write(self, address, data):
        if not data:
            return
        if not self._arena(address):
            region, offset = self.image.locate(address, len(data), PF_W)
            require(not region.flags & PF_X, "write to executable memory")
            region.data[offset:offset+len(data)] = data
            return
        # Validate the entire span before changing any guest data.
        pieces = self._pieces(address, len(data), PF_W)
        cursor = 0
        for page, offset, count in pieces:
            page.data[offset:offset+count] = data[cursor:cursor+count]
            cursor += count

    def _allocate(self, base, count, flags, owner):
        if count > MAX_PAGES - len(self.pages):
            return False
        keys = [base + i*PAGE for i in range(count)]
        if any(key in self.pages for key in keys):
            return False
        # Build first so allocation failure does not partially change mappings.
        try:
            new = {key: Page(flags, bytearray(PAGE), owner) for key in keys}
        except MemoryError:
            return False
        self.pages.update(new)
        return True

    def brk(self, requested):
        # Raw Linux brk convention: failure returns the current break.
        if not HEAP_BASE <= requested <= HEAP_END:
            return self.heap_break
        old_page, new_page = round_up(self.heap_break), round_up(requested)
        if new_page > old_page:
            if not self._allocate(old_page, (new_page-old_page)//PAGE, PF_R|PF_W, "heap"):
                return self.heap_break
        elif new_page < old_page:
            for base in range(new_page, old_page, PAGE):
                del self.pages[base]
        self.heap_break = requested
        return requested

    def mmap(self, address, length, prot, flags, fd, offset):
        if address != 0 or flags != MAP_PRIVATE_ANONYMOUS or fd != MASK64 or offset != 0:
            return -EINVAL
        if not 0 < length <= MAP_END-MAP_BASE:
            return -EINVAL
        if prot & PROT_EXEC:
            return -EPERM
        try:
            permissions = guest_permissions(prot)
        except ElfError:
            return -EINVAL
        count = round_up(length)//PAGE
        if count > MAX_PAGES - len(self.pages):
            return -ENOMEM
        run = 0
        for base in range(MAP_BASE, MAP_END, PAGE):
            run = run + 1 if base not in self.pages else 0
            if run == count:
                start = base - (count-1)*PAGE
                return start if self._allocate(start, count, permissions, "mmap") else -ENOMEM
        return -ENOMEM

    def _mapping_pages(self, address, length):
        if address % PAGE or not 0 < length <= MAP_END-MAP_BASE:
            return None
        end = address + round_up(length)
        if not MAP_BASE <= address < end <= MAP_END:
            return None
        keys = list(range(address, end, PAGE))
        # Restrict to owned anonymous mmap pages; operations with holes are
        # intentionally stricter than Linux, and always atomic.
        if any(key not in self.pages or self.pages[key].owner != "mmap" for key in keys):
            return None
        return keys

    def mprotect(self, address, length, prot):
        if prot & PROT_EXEC:
            return -EPERM
        try:
            flags = guest_permissions(prot)
        except ElfError:
            return -EINVAL
        keys = self._mapping_pages(address, length)
        if keys is None:
            return -EINVAL
        for key in keys:
            self.pages[key].flags = flags
        return 0

    def munmap(self, address, length):
        keys = self._mapping_pages(address, length)
        if keys is None:
            return -EINVAL
        for key in keys:
            del self.pages[key]
        return 0

    def report(self):
        return {"heap_break": self.heap_break, "anonymous_pages": len(self.pages),
                "heap_pages": sum(p.owner == "heap" for p in self.pages.values()),
                "mmap_pages": sum(p.owner == "mmap" for p in self.pages.values()),
                "max_anonymous_pages": MAX_PAGES, "native_mappings": False}
