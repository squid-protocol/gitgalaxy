"""#9328: a field name two classes of one file type differently still types in each class's own methods.

fmt `os.h`: `buffered_file` has `FILE* file_`, `ostream` has `file file_`. The file-wide field map cannot name one
class for `file_`, so the detector records the receiver type "" and the resolver used to keep it: `ostream::close`
calling `file_.close()` never reached `file::close` (defined out of line in os.cc).
"""

from __future__ import annotations

from gitgalaxy.core.call_resolver import CONFIDENT_RESOLUTIONS, resolve_calls
from gitgalaxy.core.detector import StructuralExtractor
from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

_HEADER = """
class file {
 public:
  void close();
};
class raw_holder {
 private:
  int* file_;
 public:
  int get() { return 1; }
};
class stream {
 private:
  file file_;
 public:
  inline void shut() {
    file_.close();
  }
  inline void shadowed() {
    int* file_ = nullptr;
    file_.close();
  }
};
"""

_SOURCE = """
#include "os.h"
void file::close() {
  int x = 1;
}
"""


def _sites() -> list[dict]:
    files = {"os.h": _HEADER, "os.cc": _SOURCE}
    ext = StructuralExtractor("cpp", LANGUAGE_DEFINITIONS)
    parsed = []
    for path, code in files.items():
        res = ext.splice(code, path)
        res["path"] = path
        res["lang_id"] = "cpp"
        parsed.append(res)
    return resolve_calls(parsed, [])[0]


def test_inline_method_reaches_the_out_of_line_method_of_its_own_field_class():
    hits = [s for s in _sites() if s["src_name"] == "shut" and s["callee"] == "close"]
    assert [(s["dst_path"], s["resolution"]) for s in hits] == [("os.cc", "scoped")]


def test_a_local_declared_with_the_field_name_keeps_its_own_type():
    # `int* file_` shadows the field: the receiver is not a `file`
    hits = [s for s in _sites() if s["src_name"] == "shadowed" and s["callee"] == "close"]
    assert hits and all(s["resolution"] not in CONFIDENT_RESOLUTIONS for s in hits)
