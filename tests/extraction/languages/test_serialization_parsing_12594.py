"""serialization_parsing (#12594): ABAP, Apex, Groovy, Scheme and Tcl had the construct and no rule."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS

SITES = {
    "abap": [
        "CALL TRANSFORMATION id SOURCE data = lt_data RESULT XML lv_xml.",
        "call transformation ztrans source xml lv_xml result root = ls_root.",
        "lv_json = /ui2/cl_json=>serialize( data = lt_data ).",
        "/ui2/cl_json=>deserialize( EXPORTING json = lv_json CHANGING data = ls_data ).",
        "lr_data = /ui2/cl_json=>generate( json = lv_json ).",
        "lv_json = xco_cp_json=>data->from_abap( ls_data )->to_string( ).",
        "xco_cp_json=>data->from_string( lv_json )->write_to( REF #( ls_data ) ).",
    ],
    "apex": [
        "String s = JSON.serialize(acct);",
        "String s = JSON.serializePretty(acct);",
        "Foo f = (Foo) System.JSON.deserialize(body, Foo.class);",
        "Foo f = (Foo) JSON.deserializeStrict(body, Foo.class);",
        "Object o = json.deserializeUntyped(body);",
        "JSONParser p = JSON.createParser(body);",
        "JSONGenerator g = JSON.createGenerator(true);",
        "String xml = doc.toXmlString();",
        "String xml = writer.getXmlString();",
        "Dom.Document d = res.getBodyDocument();",
    ],
    "groovy": [
        "def o = new JsonSlurper().parseText(body)",
        "def o = slurper.parseText text",
        "def o = new JsonSlurper().parse(file)",
        "def o = new XmlSlurper().parse(file)",
        "def o = new XmlParser(false, false).parse(file)",
        "def o = jsonSlurper.parse(reader)",
        "def s = JsonOutput.toJson(map)",
        "def s = JsonOutput.toJson map",
        "def s = JsonOutput.prettyPrint(raw)",
        "def s = builder.toPrettyString()",
        "def s = XmlUtil.serialize(node)",
        "def m = mapper.readValue(body, Map)",
    ],
    "scheme": [
        "(define data (read-json port))",
        "(write-json data out)",
        "(jsexpr->string h)",
        "(jsexpr->bytes h)",
        "(string->jsexpr s)",
        "(bytes->jsexpr b)",
        "(read-xml port)",
        "(read-xml/document port)",
        "(write-xml doc)",
        "(write-xexpr x)",
        "(string->xexpr s)",
        "(xexpr->string x)",
        "(xml->sxml port)",
        "(ssax:xml->sxml port '())",
        "(sxml->xml tree port)",
        "(s-exp->fasl v)",
        "(fasl->s-exp b)",
    ],
    "tcl": [
        "set d [json::json2dict $body]",
        "set d [::json::many-json2dict $body]",
        "set s [json::write object a 1]",
        "json::write array {*}$items",
        "set d [yaml::yaml2dict -file $path]",
        "set y [yaml::dict2yaml $d]",
        "set s [huddle jsondump $h]",
        "set fields [csv::split $line]",
        "puts [csv::join $row]",
        "csv::read2matrix $chan m , auto",
    ],
}

NOT_SITES = {
    "abap": [
        "CALL FUNCTION 'TRANSFORMATION_RUN'.",
        "CALL METHOD lo_obj->transform( ).",
        "DATA lv_json TYPE string.",
        "lv_x = zcl_json_helper=>version( ).",
    ],
    "apex": [
        "String s = myJson.serialize(acct);",
        "String s = helper.JSON.serialize(acct);",
        "JSONParser p;",
        "String k = EncodingUtil.urlEncode(v, 'UTF-8');",
    ],
    "groovy": [
        "import groovy.json.JsonSlurper",
        "def slurper = new JsonSlurper()",
        "def d = Date.parse('yyyy', s)",
        "options.parse(args)",
    ],
    "scheme": [
        "(define (read-json port) #f)",
        "(read port)",
        "(my-read-json port)",
        "(read-json-cache port)",
        "(require json)",
    ],
    "tcl": [
        "package require json",
        "set x {see json::json2dict for details}x",
        "json::write indented false",
        "my::csv::splitter $line",
        "set parts [split $line ,]",
    ],
}


def _count(lang: str, code: str) -> int:
    return len(list(LANGUAGE_DEFINITIONS[lang]["rules"]["serialization_parsing"].finditer(code)))


@pytest.mark.parametrize("lang,code", [(lang, code) for lang, cases in SITES.items() for code in cases])
def test_a_codec_call_is_one_site(lang, code):
    assert _count(lang, code) == 1


@pytest.mark.parametrize("lang,code", [(lang, code) for lang, cases in NOT_SITES.items() for code in cases])
def test_a_lookalike_is_not_a_site(lang, code):
    assert _count(lang, code) == 0
