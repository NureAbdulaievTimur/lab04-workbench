"""Reusable valid Pydantic fixtures for narrative-team offline tests."""

from __future__ import annotations

from app.schemas import Choice, SceneDraft, TechReview, UxIssue, UxReview, Verdict


def sample_scene_draft() -> SceneDraft:
    """Returns a valid SceneDraft matching all format_check constraints."""
    return SceneDraft(
        title="Вхід у покинуту лабораторію",
        narrative_role="Зав'язка епізоду — знайомство з локацією та першим вибором.",
        dialogue_blocks=[
            "Важкі гермодвері зі скрипом прочиняються.\nУсередині пахне озоном і старим пилом.",
            "Оператор: «Зв'язок нестабільний. Перевір термінал біля шлюзу».",
            "На екрані термінала блимає попередження про витік охолоджувача.",
        ],
        choices=[
            Choice(
                id="choice_inspect_terminal",
                text="Оглянути журнал термінала",
                ink_effect="~ clue_terminal = true; -> terminal_log",
            ),
            Choice(
                id="choice_seal_door",
                text="Заблокувати гермодвері",
                ink_effect="~ alert_level += 1; -> corridor_safe",
            ),
        ],
        assumptions=[
            "Дотримано правил іменування вузлів [[Ink Rules#Naming]].",
        ],
    )


def sample_tech_review() -> TechReview:
    """Returns a valid TechReview with readiness >= 4."""
    return TechReview(
        readiness=5,
        missing_cases=["Перевірити стан clue_terminal при повторному вході."],
        test_cases=[
            "Вибір choice_inspect_terminal встановлює clue_terminal = true.",
            "Вибір choice_seal_door збільшує alert_level на 1.",
            "Перевірити fallback-перехід -> END при завершенні сцени.",
        ],
    )


def sample_ux_review() -> UxReview:
    """Returns a valid UxReview with 2 issues."""
    return UxReview(
        issues=[
            UxIssue(
                category="ReadingPace",
                description="Перший блок опису можна скоротити для швидшого старту.",
                fix="Залишити 2 короткі речення перед реплікою оператора.",
            ),
            UxIssue(
                category="ScreenReader",
                description="Додати текстовий тег для звукового сигналу тривоги.",
                fix="Вказати [Звук: сигнал термінала] у першому блоці.",
            ),
        ]
    )


def sample_verdict_approve() -> Verdict:
    """Returns an APPROVE Verdict."""
    return Verdict(
        decision="APPROVE",
        comments=["Сцена відповідає технічним та UX вимогам проєкту."],
    )


def build_team_llm_routes() -> list[tuple[str, object]]:
    """Returns ScriptedLlm routes for all 4 narrative-team agents."""
    return [
        ("Narrative Writer", sample_scene_draft()),
        ("Ink/Unity Technical Architect", sample_tech_review()),
        ("UX & Accessibility Auditor", sample_ux_review()),
        ("Narrative Lead", sample_verdict_approve()),
    ]
