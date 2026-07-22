import unittest

from medical_parser.api import create_parser


class TestMedicalParser(unittest.TestCase):
    def setUp(self):
        self.parser = create_parser()

    def test_full_string(self):
        text = "Иванов Иван Иванович 01.01.1980 КТ головного мозга 12345"
        result = self.parser.parse(text)
        self.assertEqual(result["patient_name"], "Иванов Иван Иванович")
        self.assertEqual(result["birth_date"], "01.01.1980")
        self.assertIn("КТ", result["study_type"])
        self.assertIn("головного мозга", result["study_type"])
        self.assertEqual(result["study_id"], "12345")

    def test_short_name(self):
        text = "Петров Петр Петрович 12.12.1990 МРТ коленного сустава 67890"
        result = self.parser.parse(text)
        self.assertEqual(result["patient_name"], "Петров Петр Петрович")
        self.assertEqual(result["birth_date"], "12.12.1990")
        # New parser returns full name from STUDY_MAP
        self.assertIn("МРТ коленного сустава", result["study_type"])
        self.assertEqual(result["study_id"], "67890")

    def test_different_date_format(self):
        text = "Сидоров С.С. 05-05-1985 МРТ брюшной полости 54321"
        result = self.parser.parse(text)
        self.assertEqual(result["birth_date"], "05.05.1985")
        self.assertEqual(result["study_id"], "54321")

    def test_no_study_id(self):
        text = "Кузнецов К.К. 10.10.2000 Рентген грудной клетки"
        result = self.parser.parse(text)
        self.assertIsNone(result["study_id"])
        # Рентген удален из системы, "грудной" → spine_thoracic
        self.assertIn("грудного отдела", result["study_type"])

    def test_trash_words_filtering(self):
        text = (
            "Пациент: Смирнов Алексей 15.03.1975 Исследование: КТ легких Номер: 98765"
        )
        result = self.parser.parse(text)
        self.assertEqual(result["patient_name"], "Смирнов Алексей")
        self.assertEqual(result["birth_date"], "15.03.1975")
        self.assertIn("КТ", result["study_type"])
        self.assertEqual(result["study_id"], "98765")

    def test_study_id_ignores_weight(self):
        text = "Вес 135 кг Иванов Иван Иванович 01.01.1980 МРТ коленного сустава"
        result = self.parser.parse(text)
        self.assertIsNone(result["study_id"])

    def test_multiple_dates_take_first(self):
        text = "Иванов Иван 01.01.1980 12.02.2010 КТ головного мозга 12345"
        result = self.parser.parse(text)
        self.assertEqual(result["birth_date"], "01.01.1980")
        self.assertEqual(result["study_id"], "123456" if "123456" in text else "12345")
        self.assertIn("КТ", result["study_type"])
        self.assertEqual(result["patient_name"], "Иванов Иван")

    def test_study_type_removed_before_ner(self):
        text = "ГМ Петров Петр Петрович 02.02.1982 МРТ 54321"
        result = self.parser.parse(text)
        self.assertIn("головного мозга", result["study_type"])
        self.assertIn("МРТ", result["study_type"])
        self.assertEqual(result["patient_name"], "Петров Петр Петрович")
        self.assertEqual(result["study_id"], "54321")

    def test_gender_extraction(self):
        text = "Сидорова Анна 03.03.1993 МРТ брюшной полости жен 55555"
        result = self.parser.parse(text)
        self.assertEqual(result["gender"], "жен")
        self.assertEqual(result["patient_name"], "Сидорова Анна")
        self.assertIn("МРТ", result["study_type"])
        self.assertEqual(result["study_id"], "55555")

    def test_gender_from_surname_when_no_patronymic(self):
        """Пол по фамилии, когда в направлении нет ни отчества, ни «муж/жен».

        Направления приходят как «Иванов И.И.» — отчества нет, и прежняя
        логика (только окончания отчества) возвращала None. Из-за этого
        sex_suffix оставался пустым и женщине писалось «направлен».
        """
        female = self.parser.parse("Петрова А.С. МРТ головного мозга 12345")
        self.assertEqual(female["gender"], "жен")

        male = self.parser.parse("Петров А.С. МРТ головного мозга 12345")
        self.assertEqual(male["gender"], "муж")

    def test_gender_none_for_indeclinable_surname(self):
        """Несклоняемая фамилия — пол не угадываем.

        У «Шулика», «Онищук», «Шевченко» окончание не несёт рода. Неверный
        род в медицинском заключении хуже отсутствующего, поэтому None.
        """
        for surname in ("Шулика Д.А.", "Онищук А.В.", "Шевченко Т.Г."):
            with self.subTest(surname=surname):
                result = self.parser.parse(f"{surname} МРТ головного мозга 12345")
                self.assertIsNone(result["gender"])

    def test_spaced_date_and_id_length(self):
        text = "КТ грудной клетки 10 07 2009г Иванов Иван 123456"
        result = self.parser.parse(text)
        self.assertEqual(result["birth_date"], "10.07.2009")
        self.assertEqual(result["study_id"], "123456")
        # New behavior: more precise classification
        self.assertIn("КТ", result["study_type"])
        self.assertIn("грудного отдела", result["study_type"])
        self.assertEqual(result["patient_name"], "Иванов Иван")

    def test_initials_name(self):
        text = "Онищук А В 24 09 1988г муж 53191 ПКОП беспок боли"
        result = self.parser.parse(text)
        self.assertEqual(result["patient_name"], "Онищук А.В.")


if __name__ == "__main__":
    unittest.main()
