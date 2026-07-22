"""Регрессионные тесты извлечения ФИО на случаях, найденных бенчмарком.

Источник: desktop/scripts/parser_benchmark.py (прогон 520 синтетических
направлений). До исправлений точность ФИО была 86%, после — 97.7%.
"""

import unittest

from medical_parser.api import create_parser


class TestHardNameCases(unittest.TestCase):
    """ФИО, на которых Natasha NER ошибалась до добавления FIO-регэкспа."""

    @classmethod
    def setUpClass(cls):
        cls.parser = create_parser()

    def _name(self, text: str) -> str:
        return (self.parser.parse(text).get("patient_name") or "").strip()

    def test_ner_finds_no_spans_at_all(self):
        """NER не находил PER-спанов — спасает FIO-регэксп."""
        self.assertEqual(
            self._name(
                "Медведев Владимир Алексеевич 25.05.1984 МРТ локтевого сустава 29941"
            ),
            "Медведев Владимир Алексеевич",
        )

    def test_ner_drops_surname(self):
        """NER распознавал только «Имя Отчество», фамилия терялась."""
        self.assertEqual(
            self._name("Сидоров Олег Ярославович 27.05.1945 МРТ ШОП 961571"),
            "Сидоров Олег Ярославович",
        )

    def test_ner_tags_surname_as_loc(self):
        """Фамилию «Королёва» NER помечал как LOC (город)."""
        self.assertEqual(
            self._name(
                "Королёва Галина Геннадьевна 09.07.2001 МРТ ШОП с контрастом 200869"
            ),
            "Королёва Галина Геннадьевна",
        )

    def test_mr_angiography_not_glued_to_name(self):
        """«МР-ангиография» не должна превращаться в инициалы «М.Р.»."""
        self.assertEqual(
            self._name("Степанова Ирина Кирилловна 16.08.1967 МР-ангиография 410386"),
            "Степанова Ирина Кирилловна",
        )

    def test_gender_from_recovered_patronymic(self):
        """Восстановленное ФИО даёт и пол по отчеству."""
        parsed = self.parser.parse(
            "Медведев Владимир Алексеевич 25.05.1984 МРТ локтевого сустава 29941"
        )
        self.assertEqual(parsed.get("gender"), "муж")

    def test_medical_keyword_surname_kept_partially(self):
        """Фамилия-омоним мед. термина («Сустав») намеренно фильтруется:
        защита распознавания зон важнее; имя и отчество сохраняются."""
        name = self._name("Сустав Тамара Сергеевна 05.11.2000 МРТ ШОП 444692")
        self.assertEqual(name, "Тамара Сергеевна")

    def test_study_recognition_not_broken_by_fio_regex(self):
        """FIO-регэксп не мешает распознаванию зон и защите имён (Ксения ≠ КС)."""
        parsed = self.parser.parse("Попова Ксения Андреевна 03.03.1990 МРТ КС 5544")
        self.assertEqual(parsed["patient_name"], "Попова Ксения Андреевна")
        self.assertEqual(parsed["main_template_key"], "knee")


if __name__ == "__main__":
    unittest.main()
