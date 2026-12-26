"""화면과 챗봇에 보여줄 이름. MySQL의 원래 값은 바꾸지 않는다."""
TEAM_NAMES = {"team-data": "데이터팀", "team-payments": "결제팀", "team-platform": "플랫폼팀"}


def service_name(name):
    """AWSGlue -> AWS Glue, AmazonEC2 -> Amazon EC2, BigQuery -> Google BigQuery"""
    for brand in ("AWS", "Amazon", "Google"):
        if name.startswith(brand):
            return f"{brand} {name[len(brand):].strip()}"
    return f"Google {name}"


def month_name(month):
    return f"{month[:4]}년 {int(month[5:])}월"
