"""#11127: Rust struct field types, and when a `use` may give a field's name to a repo class."""

from gitgalaxy.core.call_resolver import _rust_crate_may_name
from gitgalaxy.core.receiver_types import rust_struct_field_types


def test_field_types_unwrap_box_and_skip_generic_and_alias_names():
    code = (
        "use x::Thing as Alias;\n"
        "pub struct Db<T> {\n"
        "    users: UserRepo,\n"
        "    shared: Box<dyn Store>,\n"
        "    item: T,\n"
        "    other: Alias,\n"
        "}\n"
    )
    assert rust_struct_field_types(code) == {"Db": {"users": "UserRepo", "shared": "Store"}}


def test_two_structs_of_one_name_give_no_types():
    code = "mod a {\n    struct S {\n        f: A,\n    }\n}\nmod b {\n    struct S {\n        f: B,\n    }\n}\n"
    assert rust_struct_field_types(code).get("S", {}) == {}


def test_only_a_use_of_this_crate_may_name_a_repo_class():
    assert _rust_crate_may_name("Store", ("crate::types::Store",))
    assert _rust_crate_may_name("Store", ("crate::types::*",))
    assert not _rust_crate_may_name("Client", ("reqwest::Client", "crate::types::*"))
    assert not _rust_crate_may_name("Vec", ("crate::types::*",))
    assert not _rust_crate_may_name("Store", ("std::fmt::*",))
