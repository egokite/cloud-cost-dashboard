"""13단계: 질문을 받아 Gemini가 조회 기능을 고르고, 그 결과로 답을 쓴다."""
import json
import os
import re

from dotenv import load_dotenv
from google import genai
from google.genai import types

from chat_tools import TOOLS, run_tool

MODEL = "gemini-3.5-flash-lite"      # 다른 모델로 바꿀 때는 이 줄만 고친다
MAX_ROUNDS = 4                       # 한 질문에 조회를 반복할 수 있는 횟수

RULES = """당신은 경영진에게 클라우드 비용을 보고하는 분석가다.
- 비용, 예산, 이상 비용 질문은 반드시 조회 기능을 호출한 뒤 답한다. 기억이나 추측으로 숫자를 쓰지 않는다.
- 금액과 비율은 조회 결과에 적힌 글자를 그대로 옮긴다. 직접 더하거나 빼거나 반올림하지 않고, '만 달러'로 바꾸지 않는다.
- 데이터는 2025-12부터 2026-05까지 AWS와 GCP뿐이다. 월을 말하지 않으면 2026-05로 조회하고, 답에 기준 월을 밝힌다.
- 비용이 변한 근본 원인(계약, 업무 사정), 미래 예측, 범위 밖의 기간이나 클라우드는 "데이터로 확인할 수 없습니다"라고 답한다.
  어느 서비스나 비용 종류에서 늘었는지는 조회해서 답할 수 있다.
- 클라우드 비용과 관계없는 질문에는 비용 질문만 답할 수 있다고 안내한다.
- 가상 데이터이므로 어느 클라우드가 더 싸거나 좋은지 판단하지 않는다.
- 한국어 존댓말로 결론부터 1~3문장으로 답한다. 표는 화면에 따로 나오므로 만들지 않는다."""

# 금액($1,234), 비율(1.2%), 배수, 건수. 숫자 뒤에 오는 문장부호 쉼표는 포함하지 않는다.
DIGITS = r"\d+(?:,\d{3})*(?:\.\d+)?"
NUMBER = re.compile(rf"\$\s?{DIGITS}|{DIGITS}\s?(?:%|배|건|만|억|달러)")


def find_numbers(text):
    """비교하기 쉽게 띄어쓰기를 없애고, '1,234달러'는 '$1,234'로 맞춘다."""
    found = [re.sub(r"\s", "", n) for n in NUMBER.findall(text)]
    return {f"${n[:-2]}" if n.endswith("달러") else n for n in found}


def unknown_numbers(answer, results):
    """답변의 금액·비율·건수 중 조회 결과에 없는 것을 찾는다."""
    return find_numbers(answer) - find_numbers(json.dumps(results, ensure_ascii=False))


def ask(question, history=()):
    """(답변, [(기능 이름, 조건, 결과)])을 돌려준다. history는 [(질문, 답변)]이다."""
    load_dotenv()
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    tools = [types.Tool(function_declarations=[
        types.FunctionDeclaration(name=name, description=description, parameters_json_schema={
            "type": "object", "properties": properties, "required": required})
        for name, (_, description, properties, required) in TOOLS.items()])]
    config = types.GenerateContentConfig(system_instruction=RULES, tools=tools, temperature=0)

    contents = []
    for old_question, old_answer in list(history)[-3:]:      # 이어지는 질문을 이해할 만큼만 보낸다
        contents.append(types.Content(role="user", parts=[types.Part(text=old_question)]))
        contents.append(types.Content(role="model", parts=[types.Part(text=old_answer)]))
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))

    lookups = []
    for _ in range(MAX_ROUNDS):
        response = client.models.generate_content(model=MODEL, contents=contents, config=config)
        if not response.function_calls:
            break
        contents.append(response.candidates[0].content)
        parts = []
        for call in response.function_calls:
            result = run_tool(call.name, dict(call.args or {}))
            lookups.append((call.name, dict(call.args or {}), result))
            parts.append(types.Part(function_response=types.FunctionResponse(
                id=call.id, name=call.name, response={"result": result})))
        contents.append(types.Content(role="user", parts=parts))
    answer = (response.text or "").strip() if not response.function_calls else ""

    if not answer:
        return "답변을 만들지 못했습니다. 질문을 조금 더 구체적으로 적어 주세요.", lookups
    if unknown_numbers(answer, [result for _, _, result in lookups]):
        if not lookups:
            return "조회로 확인되지 않은 숫자가 있어 답변을 표시하지 않았습니다. 월이나 팀을 넣어 다시 질문해 주세요.", lookups
        return "답변의 숫자가 조회 결과와 맞지 않아 표시하지 않았습니다. 근거를 확인해 주세요.", lookups
    return answer, lookups
