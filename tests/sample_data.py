"""Fictional sample data. No real person, phone, e-mail or company is used."""

# Deliberately fake but format-valid values used by the redaction test.
SAMPLE_PHONE = "13900001111"
SAMPLE_EMAIL = "qa.sample.user@example-fake.test"
SAMPLE_CONFIDENTIAL = "\u672c\u6bb5\u4e3a\u4e0d\u516c\u5f00\u8ba8\u8bba\uff1a\u4e0b\u5b63\u5ea6\u8c03\u4ef7\u65b9\u6848\u4e0e\u4eba\u5458\u8c03\u6574\u5f85\u5b9a\uff0c\u4ec5\u9650\u7ba1\u7406\u5c42\u77e5\u6089\u3002"

MINUTES_SEGMENTS = [
    {"visibility": "public", "text": "\u4f1a\u8bae\u8981\u70b9\uff1a\u8868\u5f70\u4e0a\u5b63\u5ea6\u4e1a\u52a1\u6210\u7ee9\uff0c\u786e\u8ba4\u4e0b\u5468\u6d3b\u52a8\u6392\u671f\u3002"},
    {"visibility": "public", "text": "\u8054\u7cfb\u4eba\u624b\u673a %s\uff0c\u90ae\u7bb1 %s\u3002" % (SAMPLE_PHONE, SAMPLE_EMAIL)},
    {"visibility": "internal", "text": SAMPLE_CONFIDENTIAL},
]

