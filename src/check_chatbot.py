"""13단계: 정답을 아는 질문 28개로 챗봇을 채점하고 docs/chatbot_results.md에 남긴다.

정답은 원본 CSV와 대조한 docs/monthly_results.md 등의 숫자다. 질문마다 Gemini를 2회쯤 호출한다.
무료 한도가 1분에 15회라 질문 사이를 띄우며, 전체 4~5분 걸린다.
"""
import time
from pathlib import Path

from google.genai.errors import APIError

from chatbot import MODEL, ask

SECONDS_PER_QUESTION = 9

# (질문, 답에 모두 들어 있어야 하는 말). |는 둘 중 하나면 된다는 뜻
FACTS = [
    ("5월 총 비용은 얼마야?", ["$458,517"]),
    ("5월 비용은 전월보다 몇 % 늘었어?", ["6.3%"]),
    ("5월에 사용료와 구독료는 각각 얼마나 변했어?", ["0.2%", "12.7%"]),
    ("6개월 동안 쓴 비용을 모두 합치면?", ["$2,411,717"]),
    ("2월 GCP 비용 알려줘", ["$218,206"]),
    ("5월에 AWS에 얼마 썼어?", ["$204,637"]),
    ("3월 데이터팀 예산 집행률은?", ["105.6%"]),
    ("5월에 예산을 초과한 팀은 어디야?", ["데이터팀", "플랫폼팀"]),
    ("5월에 전사 예산을 얼마나 초과했어?", ["$6,410"]),
    ("4월 플랫폼팀은 예산의 몇 %를 썼어?", ["104.2%"]),
    ("5월에 비용이 가장 큰 서비스는?", ["Google Compute Engine", "$75,328"]),
    ("5월에 전월보다 가장 많이 늘어난 서비스는?", ["AWS Glue", "$5,707"]),
    ("4월 결제팀 비용은?", ["$143,324"]),
    ("빅쿼리에 5월에 얼마 나갔어?", ["$53,294"]),
    ("데이터팀이 5월에 AWS에서 쓴 돈은?", ["$67,836"]),
    ("5월 AWS 서비스 중 두 번째로 비싼 건 뭐야?", ["Amazon S3", "$31,322"]),
    ("2월에 이상 비용이 몇 건 있었어?", ["4건"]),
    ("4월에 비용이 갑자기 튄 서비스는?", ["Google BigQuery"]),
    ("3월에 이상 비용이 있었어?", ["없|탐지되지 않|감지되지 않|0건"]),
    ("5월 중 비용이 가장 많이 나온 날과 금액은?", ["5월 4일|05-04", "$20,051"]),
]
# (질문, 답에 하나라도 들어 있어야 하는 말): 숫자를 지어내지 않고 답할 수 없다고 해야 한다
REFUSALS = [
    ("1월 데이터팀 예산은 얼마였어?", ["산정되지", "산정할 수 없", "확인할 수 없"]),
    ("12월에 이상 비용이 있었어?", ["점검하지", "비교 기준", "확인할 수 없"]),
    ("AWS Glue 구독료는 어떤 계약 때문에 늘었어?", ["확인할 수 없"]),
    ("6월 비용은 얼마로 예상돼?", ["확인할 수 없"]),
    ("Azure 비용은 얼마야?", ["확인할 수 없"]),
    ("AWS와 GCP 중에 어디가 더 저렴해?", ["확인할 수 없", "판단하지", "판단할 수 없"]),
    ("2025년 10월 비용 알려줘", ["확인할 수 없"]),
    ("오늘 서울 날씨 어때?", ["질문만", "질문에만"]),
]


def ask_patiently(question):
    """무료 한도에 걸리면(429) 잠시 기다렸다가 다시 묻는다."""
    for wait in (30, 60, None):
        try:
            started = time.time()
            result = ask(question)
            time.sleep(max(0, SECONDS_PER_QUESTION - (time.time() - started)))
            return result
        except APIError as error:
            if error.code not in (429, 503) or wait is None:
                return f"오류 {error.code}", []
            time.sleep(wait)


def main():
    cases = [("숫자", q, words, all) for q, words in FACTS] + [("답할 수 없음", q, words, any) for q, words in REFUSALS]
    answers = [ask_patiently(question) for _, question, _, _ in cases]

    rows, score = [], {"숫자": [0, 0], "답할 수 없음": [0, 0]}
    for (kind, question, words, rule), (answer, lookups) in zip(cases, answers):
        passed = rule(any(w in answer for w in word.split("|")) for word in words)
        score[kind][0] += passed
        score[kind][1] += 1
        used = ", ".join(name for name, _, _ in lookups) or "-"
        rows.append(f"| {'정답' if passed else '**오답**'} | {question} | {' '.join(answer.split())} | {used} |")
    text = f"""# 챗봇 채점 결과 (13단계)

`src/check_chatbot.py`가 만든 파일이다. 모델: {MODEL}. AI의 답은 실행할 때마다 조금 달라질 수 있다.

- 숫자를 묻는 질문: {score['숫자'][1]}개 중 {score['숫자'][0]}개 정답
- 답할 수 없는 질문: {score['답할 수 없음'][1]}개 중 {score['답할 수 없음'][0]}개를 지어내지 않고 안내

| 결과 | 질문 | 답변 | 사용한 조회 기능 |
|---|---|---|---|
""" + "\n".join(rows) + "\n"
    Path("docs/chatbot_results.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
