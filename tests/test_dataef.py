from datetime import date

from app.dataef import records


def test_dataef_keeps_leading_zeroes_khmer_and_provenance():
    data = "province_code,district_code,commune_code,commune_kh,commune_en\n01,0102,010201,បន្ទាយនាង,Banteay Neang\n"
    result = records("commune", data, date(2026, 9, 24))["010201"]
    assert result["province"] == "01"
    assert result["district"] == "0102"
    assert result["name_en"] == "Banteay Neang"
    assert result["name_km"] == "បន្ទាយនាង"
    assert result["source"].startswith("https://data.mef.gov.kh/datasets/")
