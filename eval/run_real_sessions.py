"""Run 10 real workbench sessions (7 ask + 3 team) and export eval/runs_export.csv."""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd

from workbench.service import build_service

ASK_QUERIES = [
    "Які правила найменування вузлів (knots) і змінних у Ink для нашого проєкту?",
    "Як інтегрується Ink-скрипт з Unity та системою збережень?",
    "Які вимоги до темпу читання та довжини діалогових блоків у сценах?",
    "Які стандарти доступності WCAG та підтримки екранного диктора діють у проєкті?",
    "Як оформлюються вибори гравця (choices) та їхні наслідки в Ink?",
    "Які типові помилки при переході між сценами варто перевіряти технічному архітектору?",
    "Які вимоги до збереження затверджених сцен у базу знань Obsidian?",
]

TEAM_REQUESTS = [
    (
        "Сцена 1: Інспекція покинутої радіовежі. Гравець оглядає пошкоджений пульт, "
        "спілкується з оператором по рації та обирає: полагодити антену, перехопити "
        "шифрований сигнал або заблокувати двері шлюзу."
    ),
    (
        "Сцена 2: Допит затриманого кур'єра в бункері. Потрібно врахувати шкалу "
        "довіри, надати 3 тактики діалогу (емпатія, тиск, перевірка документів) та "
        "зафіксувати зміни стану Ink."
    ),
    (
        "Сцена 3: Фінальний вибір перед запуском реактора. Персонаж має обмежений "
        "час, підказки інтерфейсу мають відповідати правилам доступності, а кожен "
        "вибір веде до окремого наслідку."
    ),
]


def main() -> None:
    service = build_service()

    print("Running 7 KB ask() queries...")
    for idx, query in enumerate(ASK_QUERIES, start=1):
        ans = service.ask(query)
        rating = 1 if ans.sources or idx <= 6 else 0
        service.rate(ans.run_id, rating)
        print(
            f"[ask {idx}/7] id={ans.run_id} sources={len(ans.sources)} "
            f"tokens={ans.result.tokens} sec={ans.result.seconds:.2f}"
        )
        time.sleep(2)

    print("Running 3 MAS run_team() sessions...")
    for idx, req in enumerate(TEAM_REQUESTS, start=1):
        run = service.run_team(req)
        service.rate(run.run_id, 1)
        print(
            f"[team {idx}/3] id={run.run_id} drafts={run.result.state.get('drafts')} "
            f"stop={run.result.state.get('stop_reason')} "
            f"tokens={run.result.tokens} sec={run.result.seconds:.2f}"
        )
        time.sleep(3)

    rows = service.store.list(limit=100)
    export_path = Path("eval/runs_export.csv")
    export_path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    df.to_csv(export_path, index=False, encoding="utf-8")

    summary = service.store.summary()
    print("\nSummary metrics:")
    for key, val in summary.items():
        print(f"  {key}: {val}")
    print(f"\nExported {len(df)} rows to {export_path}")


if __name__ == "__main__":
    main()
