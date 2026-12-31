"""#12593: auth_middleware in abap, apex, groovy and jcl."""

import pytest

from gitgalaxy.standards.language_standards import LANGUAGE_DEFINITIONS


def _count(lang: str, code: str) -> int:
    return len(list(LANGUAGE_DEFINITIONS[lang]["rules"]["auth_middleware"].finditer(code)))


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("abap", "  AUTHORITY-CHECK OBJECT 'S_CARRID'\n    ID 'CARRID' FIELD carrid.\n"),
        ("abap", "  authority-check object 'S_TCODE' id 'TCD' field 'SE38'.\n"),
        ("abap", "  CALL TRANSACTION 'SE38' WITH AUTHORITY-CHECK.\n"),
        ("abap", "  CALL FUNCTION 'AUTHORITY_CHECK_TCODE' EXPORTING tcode = lv_t.\n"),
        ("abap", "  GET PERMISSIONS ONLY GLOBAL AUTHORIZATION ENTITY zi_x REQUEST req RESULT res.\n"),
        ("abap", "  grant select on ZI_Travel where ( AgencyID ) = aspect pfcg_auth( S, F, ACTVT = '03' );\n"),
        ("abap", "define role ZI_Travel {\n  grant select on ZI_Travel\n    where ( AgencyID ) = 'X';\n}\n"),
        ("apex", "if (FeatureManagement.checkPermission('Approve')) {\n"),
        ("apex", "if (System.featuremanagement.checkPermission(p)) {\n"),
        ("apex", "if (Schema.sObjectType.Account.isAccessible()) {\n"),
        ("apex", "d = Security.stripInaccessible(AccessType.READABLE, rows);\n"),
        ("apex", "List<Account> a = [SELECT Id FROM Account WITH USER_MODE];\n"),
        ("apex", "Database.insert(rows, AccessLevel.USER_MODE);\n"),
        ("apex", "PageReference p = Site.login(u, pw, start);\n"),
        ("groovy", "@Secured(['ROLE_ADMIN'])\ndef index() {}\n"),
        ("groovy", "@Secured('ROLE_USER')\nclass BookController {}\n"),
        ("groovy", "if (SpringSecurityUtils.ifAllGranted('ROLE_ADMIN')) {\n"),
        ("groovy", "springSecurityService.reauthenticate user.username\n"),
        ("groovy", "sql.execute 'GRANT SELECT ON book TO reader'\n"),
        ("jcl", "//PAYJOB   JOB (ACCT),'PAY',USER=IBMUSER,PASSWORD=SECRET1\n"),
        (
            "jcl",
            "//PAYJOB   JOB (ACCT),'PAY',\n//             CLASS=A,     output class\n//             USER=IBMUSER\n",
        ),
        ("jcl", "//PAYJOB JOB 1,\n//* a comment\n//  PASSWORD=(OLD,NEW)\n"),
        ("jcl", "//PAYJOB JOB 1,\n\n//  USER=IBMUSER\n"),  # the comment line as the scanner hands it over
    ],
)
def test_auth_site_counts_once(lang, code):
    assert _count(lang, code) == 1


@pytest.mark.parametrize(
    ("lang", "code"),
    [
        ("abap", "  CALL TRANSACTION 'SE38' WITHOUT AUTHORITY-CHECK.\n"),
        ("abap", "  DATA lv_authority_check TYPE c.\n"),
        ("abap", "  CALL FUNCTION 'POPUP_TO_CONFIRM'.\n"),
        ("abap", "  lv_text = 'grant select on zi_travel'.\n"),
        ("apex", "Boolean isAccessible() { return true; }\n"),
        ("apex", "if (FeatureManagement.checkPackageBooleanValue('x')) {\n"),
        ("apex", "without sharing class Login {}\n"),
        ("groovy", "class SecuredThing { String secured }\n"),
        ("groovy", "def login = springSecurityService.currentUser\n"),
        ("jcl", "//PAYJOB   JOB (ACCT),'PAY',NOTIFY=&SYSUID\n//STEP1    EXEC PGM=IEFBR14\n"),
        ("jcl", "//PAYJOB   JOB (ACCT),'PAY'\n//STEP1    EXEC MYPROC,USER=IBMUSER\n"),
        ("jcl", "//PAYJOB   JOB (ACCT),\n//         EXEC MYPROC,PASSWORD=X\n"),
        ("jcl", "//PAYJOB   JOB (ACCT),'PAY',TYPRUN=SCAN\n//         SET USER=IBMUSER\n"),
    ],
)
def test_look_alike_does_not_count(lang, code):
    assert _count(lang, code) == 0


def test_each_jcl_job_statement_is_its_own_site():
    deck = "//A JOB 1,USER=U1,PASSWORD=P1\n//S EXEC PGM=IEFBR14\n//B JOB 2,\n// USER=U2\n"
    assert _count("jcl", deck) == 2
