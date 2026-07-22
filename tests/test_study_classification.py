"""Расширенные тесты распознавания типов исследований.

Покрывают:
- Все 24 типа исследований из STUDY_MAP (аббревиатуры врачей)
- Аббревиатуры с пунктуацией (КС., ТБС,)
- Защиту имён — Ксения не должна триггерить КС, Попов не триггерит ПОП
- Логику поглощения зон (brain < pituitary, pelvis < rectum)
- Тумблер КТ/МРТ и приоритет тумблера над текстом
- Нераспознанные исследования (graceful degradation)
"""

import unittest

from medical_parser.api import create_parser


class TestStudyAbbreviations(unittest.TestCase):
    """Все аббревиатуры из STUDY_MAP — по одному тесту на каждый тип."""

    def setUp(self):
        self.parser = create_parser()

    def _parse(self, text: str, modality: str = "МРТ") -> dict:
        return self.parser.parse(text, modality)

    # ── Голова ────────────────────────────────────────────────────────────────

    def test_brain_gm(self):
        r = self._parse("Иванов 01.01.1980 ГМ 12345")
        self.assertIn("головного мозга", r["study_type"])
        self.assertEqual(r["main_template_key"], "brain")

    def test_brain_full(self):
        r = self._parse("Иванов 01.01.1980 головной мозг 12345")
        self.assertIn("головного мозга", r["study_type"])

    def test_pituitary(self):
        r = self._parse("Иванов 01.01.1980 гипофиз 12345")
        self.assertIn("гипофиза", r["study_type"])
        self.assertEqual(r["main_template_key"], "pituitary")

    def test_orbits(self):
        r = self._parse("Иванова 01.01.1980 орбиты 12345")
        self.assertIn("орбит", r["study_type"])
        self.assertEqual(r["main_template_key"], "orbits")

    def test_sinuses_ppn(self):
        r = self._parse("Иванов 01.01.1980 ППН 12345")
        self.assertIn("пазух", r["study_type"])
        self.assertEqual(r["main_template_key"], "sinuses")

    def test_inner_ear_mmu(self):
        r = self._parse("Иванов 01.01.1980 ММУ 12345")
        self.assertIn("мозжечков", r["study_type"])
        self.assertEqual(r["main_template_key"], "inner_ear")

    def test_angiography_mra(self):
        r = self._parse("Иванов 01.01.1980 МРА 12345")
        self.assertIn("ангиограф", r["study_type"].lower())
        self.assertEqual(r["main_template_key"], "angiography")

    # ── Позвоночник ───────────────────────────────────────────────────────────

    def test_spine_cervical_shop(self):
        r = self._parse("Иванов 01.01.1980 ШОП 12345")
        self.assertIn("шейного", r["study_type"])
        self.assertEqual(r["main_template_key"], "spine_cervical")

    def test_spine_thoracic_gop(self):
        r = self._parse("Иванов 01.01.1980 ГОП 12345")
        self.assertIn("грудного", r["study_type"])
        self.assertEqual(r["main_template_key"], "spine_thoracic")

    def test_spine_lumbar_pop(self):
        r = self._parse("Иванов 01.01.1980 ПОП 12345")
        self.assertIn("пояснично", r["study_type"])
        self.assertEqual(r["main_template_key"], "spine_lumbar")

    def test_spine_lumbar_pkop(self):
        r = self._parse("Пациент 01.01.1980 ПКОП 12345")
        self.assertIn("пояснично", r["study_type"])
        self.assertEqual(r["main_template_key"], "spine_lumbar")

    def test_sacrum_kop(self):
        r = self._parse("Иванов 01.01.1980 КОП 12345")
        self.assertIn("крестца", r["study_type"])
        self.assertEqual(r["main_template_key"], "sacrum")

    def test_sacroiliac_kps(self):
        r = self._parse("Иванов 01.01.1980 КПС 12345")
        self.assertIn("крестцово-подвздошных", r["study_type"])
        self.assertEqual(r["main_template_key"], "sacroiliac")

    def test_sacroiliac_full(self):
        r = self._parse("Иванов 01.01.1980 крестцово-подвздошные сочленения 12345")
        self.assertIn("крестцово-подвздошных", r["study_type"])
        self.assertEqual(r["main_template_key"], "sacroiliac")
        # "крестцов" внутри полной фразы не должен давать зону sacrum
        self.assertNotIn("крестца и копчика", r["study_type"])

    def test_sacroiliac_sacroiliitis(self):
        r = self._parse("Иванов 01.01.1980 МРТ сакроилеит 12345")
        self.assertEqual(r["main_template_key"], "sacroiliac")

    def test_sacroiliac_with_lumbar(self):
        """ПОП и КПС — разные регионы, обе зоны в заголовке."""
        r = self._parse("Иванов 01.01.1980 ПОП и КПС 12345")
        self.assertIn("пояснично", r["study_type"])
        self.assertIn("крестцово-подвздошных", r["study_type"])

    def test_sacroiliac_indication_stays_in_anamnesis(self):
        """Сакроилеит — показание: определяет зону, но остаётся в анамнезе."""
        r = self._parse("Иванова Анна 02.02.1985 МРТ КПС, сакроилеит? 555")
        self.assertEqual(r["main_template_key"], "sacroiliac")
        self.assertEqual(r["study_type"], "МРТ крестцово-подвздошных сочленений")
        self.assertIn("сакроилеит", r["anamnesis"] or "")

    def test_sacroiliac_ileosacral(self):
        r = self._parse("Сидоров 04.04.1960 МРТ илеосакральных сочленений 888")
        self.assertEqual(r["main_template_key"], "sacroiliac")
        self.assertIsNone(r["anamnesis"])

    def test_spine_lumbar_full_phrase_not_sacrum(self):
        """Полная фраза ПКОП не должна давать шаблон крестца."""
        r = self._parse(
            "Иванов 01.01.1980 МРТ пояснично-крестцового отдела позвоночника 333"
        )
        self.assertEqual(r["main_template_key"], "spine_lumbar")
        self.assertNotIn("крестца и копчика", r["study_type"])

    def test_sacrum_genitive(self):
        """Родительный падеж: "крестца и копчика" без дублей в заголовке."""
        r = self._parse("Иванов 01.01.1980 МРТ крестца и копчика 445")
        self.assertEqual(r["main_template_key"], "sacrum")
        self.assertEqual(r["study_type"], "МРТ крестца и копчика")
        self.assertIsNone(r["anamnesis"])

    # ── Суставы ───────────────────────────────────────────────────────────────

    def test_knee_ks(self):
        r = self._parse("Иванов 01.01.1980 КС 12345")
        self.assertIn("коленного", r["study_type"])
        self.assertEqual(r["main_template_key"], "knee")

    def test_knee_lks(self):
        r = self._parse("Иванов 01.01.1980 ЛКС 12345")
        self.assertIn("коленного", r["study_type"])
        self.assertEqual(r["main_template_key"], "knee")

    def test_knee_pks(self):
        r = self._parse("Иванов 01.01.1980 ПКС 12345")
        self.assertIn("коленного", r["study_type"])
        self.assertEqual(r["main_template_key"], "knee")

    def test_shoulder(self):
        r = self._parse("Иванов 01.01.1980 плечо 12345")
        self.assertIn("плечевого", r["study_type"])
        self.assertEqual(r["main_template_key"], "shoulder")

    def test_shoulder_ps(self):
        r = self._parse("Иванов 01.01.1980 ПС 12345")
        self.assertIn("плечевого", r["study_type"])
        self.assertEqual(r["main_template_key"], "shoulder")

    def test_hip_tbs(self):
        r = self._parse("Иванов 01.01.1980 ТБС 12345")
        self.assertIn("тазобедр", r["study_type"])
        self.assertEqual(r["main_template_key"], "hip")

    def test_ankle_gss(self):
        r = self._parse("Иванов 01.01.1980 ГСС 12345")
        self.assertIn("голеностоп", r["study_type"])
        self.assertEqual(r["main_template_key"], "ankle")

    def test_foot(self):
        r = self._parse("Иванов 01.01.1980 стопа 12345")
        self.assertIn("стопы", r["study_type"])
        self.assertEqual(r["main_template_key"], "foot")

    def test_elbow(self):
        r = self._parse("Иванов 01.01.1980 локтевой сустав 12345")
        self.assertIn("локтевого", r["study_type"])
        self.assertEqual(r["main_template_key"], "elbow")

    def test_elbow_ls(self):
        r = self._parse("Иванов 01.01.1980 ЛС 12345")
        self.assertIn("локтевого", r["study_type"])
        self.assertEqual(r["main_template_key"], "elbow")

    def test_wrist_lzs(self):
        r = self._parse("Иванов 01.01.1980 ЛЗС 12345")
        self.assertIn("лучезапяст", r["study_type"])
        self.assertEqual(r["main_template_key"], "wrist")

    # ── Живот и таз ───────────────────────────────────────────────────────────

    def test_abdomen_obp(self):
        r = self._parse("Иванов 01.01.1980 ОБП 12345")
        self.assertIn("брюшной", r["study_type"])
        self.assertEqual(r["main_template_key"], "abdomen")

    def test_pelvis_omt(self):
        r = self._parse("Иванова 01.01.1980 ОМТ 12345")
        self.assertIn("малого таза", r["study_type"])
        self.assertEqual(r["main_template_key"], "pelvis")

    def test_rectum(self):
        r = self._parse("Иванов 01.01.1980 прямая кишка 12345")
        self.assertIn("прямой кишки", r["study_type"])
        self.assertEqual(r["main_template_key"], "rectum")

    def test_soft_tissues(self):
        r = self._parse("Иванов 01.01.1980 мягкие ткани 12345")
        self.assertIn("мягких тканей", r["study_type"])
        self.assertEqual(r["main_template_key"], "soft_tissues")

    # ── Нервные сплетения ─────────────────────────────────────────────────────

    def test_plexus_brachial(self):
        r = self._parse("Иванов 01.01.1980 плечевое сплетение 12345")
        self.assertIn("сплетен", r["study_type"])
        self.assertEqual(r["main_template_key"], "plexus")

    def test_plexus_lumbosacral(self):
        r = self._parse("Иванов 01.01.1980 пояснично-крестцовые сплетения 12345")
        self.assertEqual(r["main_template_key"], "plexus")

    def test_plexus_plexopathy(self):
        r = self._parse("Иванов 01.01.1980 плексопатия 12345")
        self.assertEqual(r["main_template_key"], "plexus")

    def test_plexus_does_not_shadow_shoulder_joint(self):
        """«Плечевой сустав» остаётся суставом: ключ сплетений его не перебивает."""
        r = self._parse("Иванов 01.01.1980 плечевой сустав 12345")
        self.assertEqual(r["main_template_key"], "shoulder")

    def test_plexus_does_not_shadow_lumbar_spine(self):
        """Пояснично-крестцовый ОТДЕЛ — позвоночник, а не сплетения."""
        r = self._parse("Иванов 01.01.1980 пояснично-крестцовый отдел 12345")
        self.assertEqual(r["main_template_key"], "spine_lumbar")


class TestAbbreviationsWithPunctuation(unittest.TestCase):
    """Аббревиатуры с пунктуацией — регрессия после фикса имени Ксения."""

    def setUp(self):
        self.parser = create_parser()

    def test_ks_with_dot(self):
        r = self.parser.parse("Иванов 01.01.1980 КС. беспокоит боль 12345")
        self.assertIn("коленного", r["study_type"])

    def test_ks_with_comma(self):
        r = self.parser.parse("Иванов 01.01.1980 МРТ КС, норма 12345")
        self.assertIn("коленного", r["study_type"])

    def test_ks_at_end_of_string(self):
        r = self.parser.parse("Иванов 01.01.1980 МРТ КС")
        self.assertIn("коленного", r["study_type"])

    def test_tbs_with_dot(self):
        r = self.parser.parse("Иванов 01.01.1980 ТБС. боли 12345")
        self.assertIn("тазобедр", r["study_type"])

    def test_gm_with_colon(self):
        r = self.parser.parse("Иванов 01.01.1980 ГМ: очаговые изменения 12345")
        self.assertIn("головного мозга", r["study_type"])

    def test_shop_with_comma(self):
        r = self.parser.parse("Иванов 01.01.1980 ШОП, болевой синдром 12345")
        self.assertIn("шейного", r["study_type"])


class TestNameProtection(unittest.TestCase):
    """Защита имён: Ксения и похожие имена не должны триггерить КС."""

    def setUp(self):
        self.parser = create_parser()

    def test_popov_not_triggers_pop(self):
        """Фамилия Попов не должна давать тип ПОП (ни в зонах, ни в легаси)."""
        r = self.parser.parse("Попов Иван 01.01.1980 КС 12345")
        self.assertEqual(r["main_template_key"], "knee")
        self.assertEqual(r["study_type"], "МРТ коленного сустава")
        self.assertNotIn("ПОП", r["study_type"] or "")

    def test_kseniya_not_triggers_ks(self):
        r = self.parser.parse("Ксения Иванова 01.01.1990 жен МРТ ГМ 12345")
        self.assertIn("головного мозга", r["study_type"])
        self.assertNotIn("коленного", r["study_type"])
        self.assertEqual(r["patient_name"], "Ксения Иванова")

    def test_kseniya_with_ks_study(self):
        """Ксения как пациент + КС как исследование — оба распознаются."""
        r = self.parser.parse("Ксения Иванова 01.01.1990 жен КС 12345")
        self.assertIn("коленного", r["study_type"])
        self.assertEqual(r["patient_name"], "Ксения Иванова")

    def test_ks_not_triggered_inside_word(self):
        """'кс' внутри слова не срабатывает как КС."""
        # "текст" содержит "кс" в середине, но не как отдельное слово
        r = self.parser.parse("Иванов 01.01.1980 текст направления ГМ 12345")
        self.assertNotIn("коленного", r["study_type"])
        self.assertIn("головного мозга", r["study_type"])


class TestAbsorptionLogic(unittest.TestCase):
    """Логика поглощения: более специфичная зона поглощает общую в том же регионе."""

    def setUp(self):
        self.parser = create_parser()

    def test_pituitary_absorbs_brain(self):
        """Гипофиз (weight=50) поглощает ГМ (weight=10) в регионе head."""
        r = self.parser.parse("Иванов 01.01.1980 ГМ ГИПОФИЗ 12345")
        self.assertIn("гипофиза", r["study_type"])
        self.assertNotIn("головного мозга", r["study_type"])
        self.assertEqual(r["main_template_key"], "pituitary")

    def test_rectum_absorbs_pelvis(self):
        """Прямая кишка (weight=50) поглощает малый таз (weight=30)."""
        r = self.parser.parse("Иванов 01.01.1980 прямая кишка таз 12345")
        self.assertIn("прямой кишки", r["study_type"])
        self.assertNotIn("малого таза", r["study_type"])
        self.assertEqual(r["main_template_key"], "rectum")

    def test_orbits_absorbs_brain(self):
        """Орбиты (weight=50) поглощают ГМ (weight=10) в регионе head."""
        r = self.parser.parse("Иванов 01.01.1980 ГМ орбиты 12345")
        self.assertIn("орбит", r["study_type"])
        self.assertNotIn("головного мозга", r["study_type"])

    def test_different_regions_both_shown(self):
        """Зоны из разных регионов показываются вместе."""
        r = self.parser.parse("Иванов 01.01.1980 ГМ ШОП 12345")
        self.assertIn("головного мозга", r["study_type"])
        self.assertIn("шейного", r["study_type"])

    def test_equal_weight_spine_sections_not_absorbed(self):
        """Равновесные отделы позвоночника не поглощают друг друга."""
        r = self.parser.parse("Иванов 01.01.1980 ШОП ГОП ПОП 447")
        self.assertIn("шейного", r["study_type"])
        self.assertIn("грудного", r["study_type"])
        self.assertIn("пояснично", r["study_type"])

    def test_anamnesis_organ_not_consumed(self):
        """Совпадение ключа зоны в анамнезе не съедает слова анамнеза."""
        r = self.parser.parse("Иванов 01.01.1980 МРТ ОБП, гемангиома печени 222")
        self.assertEqual(r["main_template_key"], "abdomen")
        self.assertEqual(r["study_type"], "МРТ органов брюшной полости")
        self.assertIn("печени", r["anamnesis"] or "")


class TestModalityToggle(unittest.TestCase):
    """Тумблер КТ/МРТ — тумблер всегда побеждает, текст не перебивает."""

    def setUp(self):
        self.parser = create_parser()

    def test_mrt_toggle_default(self):
        r = self.parser.parse("Иванов 01.01.1980 КС 12345", "МРТ")
        self.assertIn("МРТ", r["study_type"])
        self.assertNotIn("КТ", r["study_type"])

    def test_kt_toggle_overrides(self):
        r = self.parser.parse("Иванов 01.01.1980 КС 12345", "КТ")
        self.assertIn("КТ", r["study_type"])
        self.assertNotIn("МРТ", r["study_type"])

    def test_mrt_toggle_wins_over_kt_in_text(self):
        """Регрессия: тумблер МРТ должен побеждать, даже если текст содержит 'КТ'."""
        r = self.parser.parse("Иванов 01.01.1980 по данным КТ КС 12345", "МРТ")
        self.assertIn("МРТ", r["study_type"])
        self.assertNotIn("КТ коленного", r["study_type"])

    def test_kt_toggle_wins_over_mrt_in_text(self):
        """Тумблер КТ побеждает, даже если текст содержит 'МРТ'."""
        r = self.parser.parse("Иванов 01.01.1980 МРТ КС 12345", "КТ")
        self.assertIn("КТ", r["study_type"])

    def test_modality_applied_to_all_zones(self):
        """Тумблер КТ применяется ко всем зонам в multi-zone результате."""
        r = self.parser.parse("Иванов 01.01.1980 ГМ ШОП 12345", "КТ")
        self.assertIn("КТ", r["study_type"])
        self.assertNotIn("МРТ", r["study_type"])


class TestUnrecognizedStudy(unittest.TestCase):
    """Нераспознанные типы исследований — не должно быть сбоев."""

    def setUp(self):
        self.parser = create_parser()

    def test_uzi_not_in_system(self):
        """УЗИ не в системе — main_template_key=None, нет краша."""
        r = self.parser.parse("Иванов 01.01.1980 УЗИ молочной железы 12345")
        self.assertIsNone(r["main_template_key"])
        self.assertIsNotNone(r["study_type"])

    def test_no_study_no_crash(self):
        """Текст без типа исследования — нет краша, имя/дата парсятся."""
        r = self.parser.parse("Иванов 01.01.1980 12345")
        self.assertIsNone(r["main_template_key"])
        self.assertIsNotNone(r["patient_name"])

    def test_only_name_and_date(self):
        """Минимальный ввод — только имя и дата."""
        r = self.parser.parse("Иванов 01.01.1980")
        self.assertIsNone(r["study_id"])
        self.assertIsNotNone(r["patient_name"])
        self.assertEqual(r["birth_date"], "01.01.1980")

    def test_empty_string_no_crash(self):
        """Пустая строка — нет краша."""
        r = self.parser.parse("")
        self.assertIsNone(r["main_template_key"])


class TestGenderInferenceFromName(unittest.TestCase):
    """Вывод пола из отчества когда явный маркер не указан."""

    def setUp(self):
        self.parser = create_parser()

    def test_male_from_patronymic(self):
        r = self.parser.parse("Иванов Иван Иванович 01.01.1980 ОМТ 12345")
        self.assertEqual(r["sex"], "муж")

    def test_female_from_patronymic(self):
        r = self.parser.parse("Иванова Мария Ивановна 01.01.1980 ОМТ 12345")
        self.assertEqual(r["sex"], "жен")

    def test_explicit_marker_wins_over_patronymic(self):
        """Явный маркер пола приоритетнее отчества."""
        r = self.parser.parse("Иванов Иван Иванович 01.01.1980 жен ОМТ 12345")
        self.assertEqual(r["sex"], "жен")

    def test_no_patronymic_gender_from_surname(self):
        """Без отчества пол берётся из склоняемой фамилии.

        Раньше здесь ожидался None, но направления приходят без отчества
        («Иванов И.И.»), и пустой пол давал «направлен» вместо «направлена».
        """
        self.assertEqual(self.parser.parse("Иванов 01.01.1980 ОМТ 12345")["sex"], "муж")
        self.assertEqual(
            self.parser.parse("Иванова 01.01.1980 ОМТ 12345")["sex"], "жен"
        )

    def test_indeclinable_surname_no_gender(self):
        """Несклоняемая фамилия — пол остаётся None, угадывать нельзя."""
        r = self.parser.parse("Шевченко 01.01.1980 ОМТ 12345")
        self.assertIsNone(r["sex"])


if __name__ == "__main__":
    unittest.main()
