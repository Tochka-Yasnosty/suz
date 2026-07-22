from medical_parser.api import create_parser

def test_parse_smoke():
    result = create_parser().parse("Иванов Иван Иванович 01.01.1980 МРТ головного мозга 12345")
    assert result["patient_name"] == "Иванов Иван Иванович"
    assert result["birth_date"] == "01.01.1980"
    assert result["study_id"] == "12345"
