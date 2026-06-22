from app.modules.audit.application.audit_log_service import to_audit_detail


def test_to_audit_detail_redacts_passwords_and_tokens():
    detail = to_audit_detail(
        {
            "request": {
                "username": "alice",
                "password": "Strong-pass-2024",
                "current_password": "Old-pass-2023",
                "access_token": "secret-token",
            }
        }
    )
    assert detail == {
        "request": {
            "username": "alice",
            "password": "***",
            "current_password": "***",
            "access_token": "***",
        }
    }


def test_to_audit_detail_masks_phone_and_id_card():
    detail = to_audit_detail(
        {
            "phone": "13912345678",
            "id_card_number": "11010119900101567X",
            "remark": "正常文本，请勿遮罩",
        }
    )
    assert detail["phone"] == "139****5678"
    assert detail["id_card_number"].startswith("1101")
    assert detail["id_card_number"].endswith("567X")
    assert "*" in detail["id_card_number"]
    assert detail["remark"] == "正常文本，请勿遮罩"


def test_to_audit_detail_redacts_attachment_keys():
    detail = to_audit_detail(
        {
            "attachments": [
                {
                    "object_key": "tenants/owner/foo/bar.pdf",
                    "file_name": "合同.pdf",
                }
            ],
            "id_card_front_key": "tenants/owner/counterparty/abc.jpg",
            "image_url": "https://cdn.example.com/cover.jpg",
        }
    )
    assert detail["attachments"][0]["object_key"].startswith("<redacted:")
    assert detail["attachments"][0]["file_name"] == "合同.pdf"
    assert detail["id_card_front_key"].startswith("<redacted:")
    assert detail["image_url"].startswith("<redacted:")


def test_to_audit_detail_pii_in_unknown_field():
    # 即使字段名不在白名单内，明显的手机号/身份证号也要被遮罩
    detail = to_audit_detail({"contact": "13912345678"})
    assert detail["contact"] == "139****5678"


def test_to_audit_detail_redacts_embedded_pii_in_free_text():
    detail = to_audit_detail(
        {
            "message": "新增客户张三，身份证号11010119900101567X，电话13900001111",
        }
    )

    assert "11010119900101567X" not in detail["message"]
    assert "13900001111" not in detail["message"]
    assert "1101**********567X" in detail["message"]
    assert "139****1111" in detail["message"]
