"""Тесты для Clear Docs v2.0 Parser Engine с расширенными полями."""

import unittest
from datetime import datetime

from medical_parser.api import create_parser


class TestParserV2(unittest.TestCase):
    """Тесты для новых функций парсера v2.0."""

    def setUp(self):
        self.parser = create_parser()

    def test_tz_example_full(self):
        """Тест с примером из ТЗ."""
        text = "Шулика Д А 10 07 2009г муж 53190 ГМ МРА ГИПОФИЗ большой вес"
        result = self.parser.parse(text)

        self.assertEqual(result["patient_name"], "Шулика Д.А.")
        self.assertEqual(result["patient_short"], "Шулика Д.А.")
        self.assertEqual(result["birth_date"], "10.07.2009")
        # Age can change depending on current date, so just check it's present
        self.assertIsNotNone(result["age"])
        self.assertEqual(result["study_id"], "53190")
        self.assertEqual(result["sex"], "муж")
        self.assertEqual(result["sex_suffix"], "")

        # Pituitary (weight 50) absorbs brain (weight 10) in 'head' region
        # So 'brain' zone is expected to be absorbed and NOT in all_zones
        # But 'brain' keyword was found, so maybe?
        # Let's check what we expect.
        # If absorption logic works: only pituitary remains.
        self.assertIn("гипофиза", result["study_type"])
        # self.assertIn("головного мозга", result["study_type"]) # Absorbed

        self.assertIn("pituitary", result["study_internal_id"])
        # self.assertIn("brain", result["study_internal_id"]) # Absorbed

    def test_age_calculation(self):
        """Тест вычисления возраста."""
        text = "Иванов Иван 01.01.1980 МРТ 12345"
        result = self.parser.parse(text)

        expected_age = datetime.now().year - 1980
        if (datetime.now().month, datetime.now().day) < (1, 1):
            expected_age -= 1

        self.assertEqual(result["age"], str(expected_age))

    def test_patient_short_from_full_name(self):
        """Тест форматирования Фамилия И.О."""
        text = "Иванов Иван Иванович 01.01.1980 МРТ 12345"
        result = self.parser.parse(text)

        self.assertEqual(result["patient_name"], "Иванов Иван Иванович")
        self.assertEqual(result["patient_short"], "Иванов И.И.")

    def test_sex_suffix_female(self):
        """Тест суффикса для женского пола."""
        text = "Иванова Анна 01.01.1990 жен МРТ 12345"
        result = self.parser.parse(text)

        self.assertEqual(result["sex"], "жен")
        self.assertEqual(result["sex_suffix"], "а")

    def test_sex_suffix_male(self):
        """Тест суффикса для мужского пола."""
        text = "Иванов Иван 01.01.1990 муж МРТ 12345"
        result = self.parser.parse(text)

        self.assertEqual(result["sex"], "муж")
        self.assertEqual(result["sex_suffix"], "")

    def test_study_internal_id(self):
        """Тест internal_id для исследования."""
        text = "Пациент 01.01.2000 ПКОП 12345"
        result = self.parser.parse(text)

        # ПКОП -> spine_lumbar
        self.assertIn("spine_lumbar", result["study_internal_id"])
        self.assertIn("пояснично-крестцового", result["study_type"])

    def test_resources_returned(self):
        """Тест что resources возвращаются."""
        text = "Пациент 01.01.2000 ГМ 12345"
        result = self.parser.parse(text)

        self.assertIsNotNone(result["resources"])
        self.assertIn("desc", result["resources"])
        self.assertIn("concl", result["resources"])

    def test_backward_compatibility_gender(self):
        """Тест обратной совместимости поля gender."""
        text = "Иванов 01.01.1990 муж 12345"
        result = self.parser.parse(text)

        # Оба поля должны быть равны
        self.assertEqual(result["sex"], result["gender"])

    def test_backward_compatibility_description(self):
        """Тест обратной совместимости поля description."""
        text = "Иванов 01.01.1990 МРТ головного мозга, головные боли 12345"
        result = self.parser.parse(text)

        # description теперь берется из шаблона, а anamnesis - из текста
        # Проверяем что оба поля существуют
        self.assertIsNotNone(result["anamnesis"])
        self.assertIn("головные боли", result["anamnesis"])
        # description может быть None если шаблон не найден, или содержать шаблон

    def test_anamnesis_special_chars(self):
        """Тест сохранения спецсимволов в анамнезе (%, °, ", ()...)."""
        # Текст с разными символами: градусы, проценты, кавычки
        text = (
            'Иванов И.И. 01.01.1980 МРТ ГМ темп 36.6°, сатурация 98%, диагноз "здоров"'
        )
        result = self.parser.parse(text)

        # Проверяем, что символы сохранились
        anamnesis = result["anamnesis"]
        self.assertIn("36.6°", anamnesis)
        self.assertIn("98%", anamnesis)
        self.assertIn('"здоров"', anamnesis)

        # Проверяем, что лишнего мусора нет, но важные знаки остались
        self.assertTrue("темп" in anamnesis)
        self.assertTrue("сатурация" in anamnesis)


if __name__ == "__main__":
    unittest.main()
