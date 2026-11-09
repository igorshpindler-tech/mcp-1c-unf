"""Static integration contracts, not a substitute for executing BSL under restricted users.

The negative probes check that dangerous changes are detected; no fake 1C engine,
duplicated business implementation, users, or database records are involved.
"""
from pathlib import Path
import re
import unittest
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "src/unf_read/DataProcessors/unf_ЧтениеДанных/Ext/ManagerModule.bsl"
ROLE = ROOT / "src/unf_read/Roles/unf_ЧтениеДанных/Ext/Rights.xml"


def code_only(text):
    # BSL strings use doubled quotes, including multiline query literals.
    return re.sub(r'"(?:""|[^"])*"|//[^\r\n]*', " ", text)


def routines(text):
    pattern = re.compile(
        r"(?ims)^\s*(?:Функция|Процедура)\s+(\w+)\s*\((.*?)\)"
        r"(?:\s+Экспорт)?(.*?)^\s*Конец(?:Функции|Процедуры)\b"
    )
    result = {}
    for match in pattern.finditer(text):
        name = match[1].lower()
        if name in result:
            raise AssertionError(f"Duplicate BSL routine: {name}")
        result[name] = (match[2], match[3])
    return result


def reachable_from_dispatch(text):
    found = routines(text)
    pending = ["выполнитьинструмент"]
    reached = set()
    while pending:
        name = pending.pop()
        if name in reached or name not in found:
            continue
        reached.add(name)
        calls = re.findall(r"(?<![.\w])(\w+)\s*\(", code_only(found[name][1]))
        pending.extend(call.lower() for call in calls)
    return {name: found[name][1] for name in reached}


def read_boundary_violations(text):
    violations = []
    forbidden = re.compile(
        r"\b(?:УстановитьПривилегированныйРежим|Выполнить|Вычислить|"
        r"СоздатьОбъект|СоздатьДокумент|СоздатьЭлемент|СоздатьМенеджерЗаписи|"
        r"СоздатьНаборЗаписей|Записать|Удалить|УстановитьПометкуУдаления|"
        r"НастроитьДоступ|УдалитьДоступ|НастроитьПрайс)\s*\(", re.I
    )
    for name, body in reachable_from_dispatch(text).items():
        # Removing a literal field from an output structure is not a database delete.
        # Object/record Delete() has no string-key argument and remains forbidden.
        body = re.sub(r'\.\s*Удалить\s*\(\s*"(?:""|[^"])*"\s*\)', ".remove_output_field()", body, flags=re.I)
        stripped = code_only(body)
        # Query.Выполнить() is read-only. Unqualified Выполнить(...) is dynamic BSL.
        stripped = re.sub(r"\.\s*Выполнить\s*\(", ".query_execute(", stripped, flags=re.I)
        if forbidden.search(stripped):
            violations.append(name)
    return violations


class AccessPolicyContracts(unittest.TestCase):
    """Inspects the integrated BSL implementation, not a replica."""

    @classmethod
    def setUpClass(cls):
        cls.text = SOURCE.read_text(encoding="utf-8-sig")
        cls.functions = routines(cls.text)

    def test_principal_has_no_caller_controlled_argument_or_settings_fallback(self):
        arguments, body = self.functions["контекстдоступа"]
        self.assertEqual(arguments.strip(), "")
        self.assertIn("ПользователиИнформационнойБазы.ТекущийПользователь()", body)
        self.assertIn("РегистрСведений.unf_ДоступMCP", body)
        self.assertNotIn("ХранилищеОбщихНастроек", code_only(body))
        self.assertNotRegex(code_only(body), r"(?i)\bАргументы\b")
        self.assertRegex(body, r"Количество\(\)\s*<>\s*1\s+Тогда\s+ВызватьИсключение")
        self.assertRegex(body.rstrip(), r'ВызватьИсключение\s+"[^"]+";$')

    def test_deleted_group_nonbuyer_or_missing_counterparty_cannot_be_bound(self):
        _, body = self.functions["проверитьконтрагентадоступа"]
        for restriction in ("К.Ссылка = &Контрагент", "К.Покупатель", "НЕ К.ПометкаУдаления", "НЕ К.ЭтоГруппа"):
            with self.subTest(restriction=restriction):
                self.assertIn(restriction, body)
        self.assertIn("ВЫБРАТЬ РАЗРЕШЕННЫЕ", body)
        self.assertRegex(body, r"Пустой\(\)\s+Тогда\s+ВызватьИсключение")
        self.assertNotIn("ПолучитьОбъект", code_only(body))

    def test_invalid_scope_does_not_fall_through_to_unrestricted_access(self):
        _, body = self.functions["ограничитьклиента"]
        self.assertRegex(body, r'Контекст\.mode\s*=\s*"b2b"')
        self.assertIn("= &КлиентДоступа", body)
        self.assertIn("ПроверитьКонтрагентаДоступа(Контекст.client_id)", body)
        self.assertRegex(body, r"Иначе\s+ВызватьИсключение")

    def test_unknown_input_fields_and_missing_object_id_are_rejected(self):
        _, body = self.functions["проверитьаргументы"]
        self.assertRegex(body, r"Допустимые\.Найти\(Пара.Ключ\)\s*=\s*Неопределено\s+Тогда\s+ВызватьИсключение")
        self.assertRegex(body, r'НЕ Аргументы.Свойство\("id"\)\s+Тогда\s+ВызватьИсключение')
        for dangerous_name in ("trusted_client_id", "user_id", "mode", "query", "price_type_id", "organization_id"):
            with self.subTest(name=dangerous_name):
                self.assertNotRegex(body, rf'Допустимые\.Добавить\("{dangerous_name}"\)')
        self.assertIn("КаноническийUUID(Пара.Значение)", body)

    def test_access_changes_require_administrator_and_no_privilege_escalation(self):
        for name in ("настроитьдоступ", "удалитьдоступ"):
            with self.subTest(name=name):
                _, body = self.functions[name]
                self.assertRegex(body.lstrip(), r'Если НЕ РольДоступна\("ПолныеПрава"\) Тогда ВызватьИсключение')
                self.assertIn("РегистрыСведений.unf_ДоступMCP.СоздатьМенеджерЗаписи()", body)
        self.assertNotIn("УстановитьПривилегированныйРежим", code_only(self.text))

    def test_price_is_server_selected_and_missing_configuration_has_no_default(self):
        arguments, body = self.functions["получитьвидценmcp"]
        self.assertEqual(arguments.strip(), "")
        self.assertIn("РегистрСведений.unf_НастройкиMCP", body)
        self.assertRegex(body, r"Количество\(\)\s*=\s*0\s+Тогда\s+Возврат Неопределено")
        self.assertIn("ПроверитьВидЦенMCP(Настройки[0].Значение)", body)
        setter = self.functions["настроитьпрайс"][1]
        self.assertRegex(setter.lstrip(), r'Если НЕ РольДоступна\("ПолныеПрава"\) Тогда ВызватьИсключение')
        self.assertNotIn("ХранилищеОбщихНастроек", code_only(self.text))


class IntegratedReadContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SOURCE.read_text(encoding="utf-8-sig")
        cls.functions = routines(cls.text)

    def test_dispatch_enforces_auth_and_runtime_schema_before_business_reads(self):
        _, body = self.functions["выполнитьинструмент"]
        first_branch = body.index('Если Имя = "clients_list"')
        prefix = body[:first_branch]
        self.assertIn("КонтекстДоступа()", prefix)
        self.assertIn("ПроверитьАргументы(Имя, Аргументы)", prefix)
        self.assertIn("РегистрСведений.unf_ДоступMCP", self.functions["контекстдоступа"][1])

    def test_tool_calls_cannot_reach_writes_or_dynamic_execution(self):
        self.assertEqual(read_boundary_violations(self.text), [])
        for routine in ("настроитьдоступ", "удалитьдоступ", "настроитьпрайс"):
            self.assertNotIn(routine, reachable_from_dispatch(self.text))

    def test_foreign_order_uuid_cannot_skip_owner_check_before_nested_reads(self):
        body = self.functions["заказы"][1]
        guard = body.index('ОграничитьКлиента(Контекст, Текст, Параметры, "Т.Контрагент")')
        object_filter = body.index("И Т.Ссылка = &Ссылка")
        checked_parent = body.index("Единственный(Страница(Текст, Параметры, 0, 1))")
        self.assertLess(guard, object_filter)
        self.assertLess(object_filter, checked_parent)
        for reader in ("ТабличнаяЧасть", "ОплатыЗаказа", "ИсполнениеЗаказа"):
            self.assertGreater(body.index(reader + "("), checked_parent)
        self.assertIn("И Т.Контрагент = &КлиентФильтр", body)
        self.assertNotIn('Параметры.Вставить("КлиентДоступа"', body)

    def test_contact_and_contract_expansion_stays_under_checked_customer(self):
        body = self.functions["клиенты"][1]
        guard = body.index('ОграничитьКлиента(Контекст, Текст, Параметры, "Т.Ссылка")')
        checked_parent = body.index("Единственный(Страница(Текст, Параметры, 0, 1))")
        self.assertLess(guard, checked_parent)
        for reader in ("КонтактнаяИнформацияКлиента", "КонтактыКлиента", "КонтактнаяИнформацияКонтактовКлиента", "ДоговорыКлиента"):
            self.assertGreater(body.index(reader + "("), checked_parent)
        self.assertIn("Контрагент = &Клиент", self.functions["контактыклиента"][1])
        contacts = self.functions["контактнаяинформацияконтактовклиента"][1]
        self.assertIn("Контрагент = &Клиент", contacts)
        self.assertIn("ПО Т.Ссылка = Связь.Контакт", contacts)
        self.assertIn("Т.Владелец = &Клиент", self.functions["договорыклиента"][1])

    def test_price_list_selection_is_internal_only_and_missing_price_is_explicit(self):
        dispatch = self.functions["выполнитьинструмент"][1]
        branch = dispatch[dispatch.index('Имя = "price_types_list"'):dispatch.index('Имя = "product_prices"')]
        self.assertRegex(branch, r'Контекст.mode <> "internal" Тогда ВызватьИсключение')
        prices = self.functions["ценытовара"][1]
        self.assertIn("ПолучитьВидЦенMCP()", prices)
        self.assertIn('"price_type_not_configured"', prices)
        self.assertNotRegex(prices, r'ЗначениеПараметра\(Аргументы,\s*"price_type_id"')

    def test_negative_probe_detects_accidentally_exposed_admin_setter(self):
        changed = self.text.replace("Контекст = КонтекстДоступа();", 'НастроитьДоступ("ignored", "internal");\nКонтекст = КонтекстДоступа();', 1)
        self.assertNotEqual(changed, self.text)
        self.assertIn("выполнитьинструмент", read_boundary_violations(changed))

    def test_negative_probe_detects_privileged_read_regression(self):
        changed = self.text.replace("Контекст = КонтекстДоступа();", "УстановитьПривилегированныйРежим(Истина);\nКонтекст = КонтекстДоступа();", 1)
        self.assertNotEqual(changed, self.text)
        self.assertIn("выполнитьинструмент", read_boundary_violations(changed))

    def test_business_role_cannot_modify_access_bindings(self):
        role = ET.parse(ROLE).getroot()
        ns = {"r": "http://v8.1c.ru/8.2/roles"}
        for name in ("unf_ДоступMCP", "unf_НастройкиMCP"):
            with self.subTest(register=name):
                access = [obj for obj in role.findall("r:object", ns) if obj.findtext("r:name", namespaces=ns) == "InformationRegister." + name]
                self.assertEqual(len(access), 1, "Registry read rights must be explicitly declared")
                enabled = {right.findtext("r:name", namespaces=ns) for right in access[0].findall("r:right", ns) if right.findtext("r:value", namespaces=ns) == "true"}
                self.assertEqual(enabled, {"Read", "View"})

    def test_one_binding_per_infobase_user_is_enforced_by_database_key(self):
        doc = ET.parse(ROOT / "src/unf_read/InformationRegisters/unf_ДоступMCP.xml").getroot()
        ns = {"m": "http://v8.1c.ru/8.3/MDClasses", "v8": "http://v8.1c.ru/8.1/data/core"}
        register = doc.find("m:InformationRegister", ns)
        self.assertEqual(register.findtext("m:Properties/m:InformationRegisterPeriodicity", namespaces=ns), "Nonperiodical")
        self.assertEqual(register.findtext("m:Properties/m:WriteMode", namespaces=ns), "Independent")
        dimensions = register.findall("m:ChildObjects/m:Dimension", ns)
        self.assertEqual(len(dimensions), 1)
        self.assertEqual(dimensions[0].findtext("m:Properties/m:Name", namespaces=ns), "UUIDПользователя")
        self.assertEqual(dimensions[0].findtext("m:Properties/m:Type/v8:StringQualifiers/v8:Length", namespaces=ns), "36")
        self.assertEqual(dimensions[0].findtext("m:Properties/m:DenyIncompleteValues", namespaces=ns), "true")


if __name__ == "__main__":
    unittest.main()
