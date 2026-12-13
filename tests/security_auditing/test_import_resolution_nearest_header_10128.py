"""
#10128: several same-named C-family headers, and the token's path context picks none (a bare `"Utilities.h"`, or a
framework prefix no directory has, `<AsyncDisplayKit/ASVideoNode.h>`): the header in the importer's own tree is the
one its include path reaches (the #6266 rule); no shared directory, or a tie, still draws no edge.
"""

import pytest

from gitgalaxy.core.network_risk_sensor import NetworkRiskSensor


def _edges(files):
    parsed = [{"path": p, "lang_id": lang, "raw_imports": list(imps), "classes": []} for p, lang, imps in files]
    return set(NetworkRiskSensor().resolve_import_edges(parsed))


_LANGS = [("objective-c", "m", "h"), ("c", "c", "h"), ("cpp", "cpp", "hpp")]


@pytest.mark.parametrize("lang, src, hdr", _LANGS)
def test_a_bare_name_takes_the_header_in_the_importers_tree(lang, src, hdr):
    near = f"examples/Tube/Sample/Models/Utilities.{hdr}"
    files = [
        (f"examples/Tube/Sample/App.{src}", lang, [f"Utilities.{hdr}"]),
        (near, lang, []),
        (f"examples/Gram/Sample/Utilities.{hdr}", lang, []),
        (f"examples/Layout/Sample/Utilities.{hdr}", lang, []),
    ]
    assert _edges(files) == {(f"examples/Tube/Sample/App.{src}", near)}


def test_a_framework_prefix_no_directory_has_takes_the_nearest_header():
    files = [
        ("Source/ASVideoNode.mm", "objective-c", ["AsyncDisplayKit/ASVideoNode.h"]),
        ("Source/ASVideoNode.h", "objective-c", []),
        ("examples/Videos/Sample/ASVideoNode.h", "objective-c", []),
    ]
    assert _edges(files) == {("Source/ASVideoNode.mm", "Source/ASVideoNode.h")}


def test_nothing_shared_draws_no_edge():
    files = [
        ("examples_extra/Node.mm", "objective-c", ["AsyncDisplayKit/ASVideoNode.h"]),
        ("Source/ASVideoNode.h", "objective-c", []),
        ("examples/Videos/Sample/ASVideoNode.h", "objective-c", []),
    ]
    assert _edges(files) == set()


def test_a_tie_draws_no_edge():
    files = [
        ("app/Main.m", "objective-c", ["Utilities.h"]),
        ("app/a/Utilities.h", "objective-c", []),
        ("app/b/Utilities.h", "objective-c", []),
    ]
    assert _edges(files) == set()


def test_a_directory_only_a_sibling_module_has_stays_unmatched():
    # SDWebImage.h's `<SDWebImage/MKAnnotationView+WebCache.h>`: the file lives only under SDWebImageMapKit/.
    files = [
        ("WebImage/SDWebImage.h", "objective-c", ["SDWebImage/MKAnnotationView+WebCache.h"]),
        ("SDWebImageMapKit/MapKit/MKAnnotationView+WebCache.h", "objective-c", []),
        ("SDWebImageMapKit/include/SDWebImageMapKit/MKAnnotationView+WebCache.h", "objective-c", []),
    ]
    assert _edges(files) == set()


def test_a_language_without_literal_includes_is_untouched():
    files = [
        ("a/b/main.py", "python", ["util"]),
        ("a/b/c/util.py", "python", []),
        ("a/d/util.py", "python", []),
    ]
    assert _edges(files) == set()
