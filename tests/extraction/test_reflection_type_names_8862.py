"""reflection_metaprogramming reads a call or keyword form, not a type name or import (#8862, unplanted_family_contracts.md).

C# `using System.Reflection.Emit;`, a Java `ClassLoader` type name and Rust `PhantomData` matched as sites.
"""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SITES = {
    "csharp": (
        'MethodInfo m = typeof(Foo).GetMethod("Bar");',
        "var o = Activator.CreateInstance(t);",
        "il.Emit(OpCodes.Ret);",
        "ILGenerator il = mb.GetILGenerator();",
        "var a = System.Reflection.Assembly.GetExecutingAssembly();",
    ),
    "java": (
        'Class.forName("Foo");',
        "m.invoke(o);  Method.invoke(o);",
        "ClassLoader.getSystemClassLoader();",
        "cl = obj.getClass().getClassLoader();",
        'c = loader.loadClass("Foo");',
    ),
    "rust": ("TypeId::of::<T>()", "macro_rules! foo {}", "quote! { fn f() {} }"),
}
NOT_SITES = {
    "csharp": ("using System.Reflection;", "using System.Reflection.Emit;", "void Emit(int x) {}"),
    "java": ("ClassLoader loader;", "import java.lang.ClassLoader;"),
    "rust": (
        "marker: PhantomData<T>,",
        "use std::marker::PhantomData;",
        "UnsafeCell::new(1)",
        "std::mem::transmute(x)",
    ),
}


def _cases(table):
    return [(lang, text) for lang, texts in table.items() for text in texts]


@pytest.mark.parametrize(("lang", "text"), _cases(SITES))
def test_a_reflection_call_still_counts(lang, text):
    assert LANGUAGE_DEFINITIONS[lang]["rules"]["reflection_metaprogramming"].search(text)


@pytest.mark.parametrize(("lang", "text"), _cases(NOT_SITES))
def test_a_type_name_or_import_is_not_a_site(lang, text):
    assert not LANGUAGE_DEFINITIONS[lang]["rules"]["reflection_metaprogramming"].search(text)


# #11125: a foreign-function form is an `ipc_rpc_bridges` site, not reflection (owner ruling 2026-12-29).
JNI = (
    "native int f();",
    "public native void f(int a) throws IOException;",
    "private static native long[] f(long handle);",
    "private native static int f(int a);",
    "native synchronized void f();",
    "public native <T> T get(Class<T> type);",
    "public native Map<String, List<Integer>> f();",
    "private native void f(int a,\n        int b);",
    "native void f(@Size(max = 3) int a);",
    "public native @Nullable String f();",
    "public static native\n    String f();",
)
OTHER_FOREIGN = (
    ("java", "Linker linker = Linker.nativeLinker();", 0),  # only obtains the linker: the binding call is the site
    ("java", "var h = Linker.nativeLinker().downcallHandle(addr, descriptor);", 1),
    ("java", "boolean native_ = isNative(path);", 0),
    ("kotlin", "external fun f(): Int", 1),
    ("scala", "@native def f(): Int", 1),
)


@pytest.mark.parametrize("lang", ("java", "groovy"))
@pytest.mark.parametrize("text", JNI)
def test_a_jni_declaration_is_one_bridge_and_not_reflection(lang, text):
    rules = LANGUAGE_DEFINITIONS[lang]["rules"]
    assert len(list(rules["ipc_rpc_bridges"].finditer(text))) == 1
    assert not rules["reflection_metaprogramming"].search(text)


@pytest.mark.parametrize(("lang", "text", "bridges"), OTHER_FOREIGN)
def test_other_foreign_forms_are_not_reflection(lang, text, bridges):
    rules = LANGUAGE_DEFINITIONS[lang]["rules"]
    assert len(list(rules["ipc_rpc_bridges"].finditer(text))) == bridges
    assert not rules["reflection_metaprogramming"].search(text)
