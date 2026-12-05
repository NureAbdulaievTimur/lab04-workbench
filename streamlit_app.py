"""Streamlit developer workbench for Narrative Interactive Fiction (Unity + Ink)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from workbench.exporters import slugify
from workbench.service import WorkbenchService, build_service

MAX_TEAM_RUNS = 10

NODE_LABELS: dict[str, str] = {
    "intake": "1. Валідація запиту",
    "retrieve_context": "2. Пошук контексту в базі знань",
    "writer": "3. Написання чернетки сцени (Writer)",
    "format_check": "4. Перевірка формату SceneDraft",
    "ink_architect": "5a. Технічний аудит Ink/Unity",
    "ux_auditor": "5b. UX та WCAG аудит",
    "reviews": "6. Об'єднання результатів аудитів",
    "narrative_lead": "7. Фінальне рішення Narrative Lead",
    "gate": "8. Маршрутизація результату",
    "publish": "9. Публікація звіту та сценарію",
    "reject": "Відхилення некоректного запиту",
}


@st.cache_resource
def cached_service() -> WorkbenchService:
    """Builds and caches the live WorkbenchService."""
    return build_service()


def get_service() -> WorkbenchService:
    """Returns injected test/demo service from session_state or the cached live service."""
    injected = st.session_state.get("service")
    if injected is not None:
        return injected
    try:
        return cached_service()
    except Exception as exc:
        st.error(f"Помилка ініціалізації сервісу: {exc}")
        st.info(
            "Перевірте файл `.env` (GEMINI_API_KEY, OBSIDIAN_VAULT, CHROMA_PATH) "
            "та перезапустіть застосунок."
        )
        st.stop()


def _init_session_state() -> None:
    if "messages" not in st.session_state:
        st.session_state["messages"] = []
    if "team_runs" not in st.session_state:
        st.session_state["team_runs"] = 0
    if "last_team_run" not in st.session_state:
        st.session_state["last_team_run"] = None


def _render_kb_tab(service: WorkbenchService) -> None:
    for msg in st.session_state["messages"]:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if msg.get("invalid_citations"):
                st.warning(
                    "Непідтверджені посилання: " + ", ".join(msg["invalid_citations"])
                )
            if msg.get("fragments"):
                with st.expander(f"Знайдені фрагменти ({len(msg['fragments'])})"):
                    for frag in msg["fragments"]:
                        st.markdown(
                            f"**{frag['source']}** (`{frag['path']}`, distance={frag['distance']:.4f})"
                        )
                        st.text(frag["text"])

    prompt = st.chat_input("Запитайте про правила Ink, дизайн сцен або проєктну базу знань...")
    if not prompt:
        return

    st.session_state["messages"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.status("Пошук у базі знань...", expanded=False) as status:
            def _on_kb_event(record: dict) -> None:
                for fn in record.get("function_calls") or []:
                    status.write(f"Виклик інструмента: `{fn}`")

            answer = service.ask(prompt, on_event=_on_kb_event)
            status.update(label="Готово", state="complete", expanded=False)

        linked = answer.linked_text
        st.markdown(linked)
        if answer.invalid_citations:
            st.warning(
                "Непідтверджені посилання: " + ", ".join(answer.invalid_citations)
            )
        if answer.fragments:
            with st.expander(f"Знайдені фрагменти ({len(answer.fragments)})"):
                for frag in answer.fragments:
                    st.markdown(
                        f"**{frag['source']}** (`{frag['path']}`, distance={frag['distance']:.4f})"
                    )
                    st.text(frag["text"])

        st.session_state["messages"].append(
            {
                "role": "assistant",
                "content": linked,
                "sources": answer.sources,
                "invalid_citations": answer.invalid_citations,
                "fragments": answer.fragments,
                "run_id": answer.run_id,
            }
        )


def _render_team_tab(service: WorkbenchService) -> None:
    limit_reached = st.session_state["team_runs"] >= MAX_TEAM_RUNS

    with st.form("team_form"):
        scene_prompt = st.text_area(
            "Опис сцени для команди агентів",
            placeholder=(
                "Наприклад: Сцена входу в покинуту лабораторію під станцією: "
                "гравець знаходить пошкоджений термінал і має 3 вибори з впливом на довіру та тривогу."
            ),
            height=120,
        )
        submitted = st.form_submit_button(
            "Запустити команду",
            disabled=limit_reached,
        )

    if limit_reached:
        st.warning(f"Досягнуто ліміту запусків команди в цій сесії ({MAX_TEAM_RUNS}).")

    if submitted and scene_prompt.strip() and not limit_reached:
        st.session_state["team_runs"] += 1
        with st.status("Виконання мультиагентного конвеєра...", expanded=True) as status:
            seen_nodes: set[str] = set()

            def _on_team_event(record: dict) -> None:
                node = str(record.get("node") or "").split("@")[0]
                if node and node not in seen_nodes:
                    seen_nodes.add(node)
                    status.write(NODE_LABELS.get(node, node))

            run = service.run_team(scene_prompt.strip(), on_event=_on_team_event)
            status.update(label="Сцену сформовано", state="complete", expanded=False)

        st.session_state["last_team_run"] = run

    run = st.session_state.get("last_team_run")
    if run is None:
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Чернеток", int(run.result.state.get("drafts", 0) or 0))
    c2.metric("Викликів LLM", run.result.llm_calls)
    c3.metric("Токенів", run.result.tokens)
    c4.metric("Час, с", f"{run.result.seconds:.2f}")

    st.markdown(run.report)

    if run.ink_script:
        with st.expander("Попередній перегляд .ink сценарію"):
            st.code(run.ink_script, language="text")

    file_slug = slugify(str(run.scene.get("title") or f"scene-{run.run_id}"))
    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Завантажити звіт (.md)",
        data=run.report,
        file_name=f"{file_slug}.md",
        mime="text/markdown",
    )
    dl2.download_button(
        "Завантажити скрипт (.ink)",
        data=run.ink_script,
        file_name=f"{file_slug}.ink",
        mime="text/plain",
    )

    st.divider()
    st.subheader("Перевірка людиною")
    reviewer = st.text_input("Ваше ім'я", key="reviewer_name")
    confirmed = st.checkbox(
        "Підтверджую, що перевірив(ла) сцену та готовий(а) зберегти її в Obsidian",
        key="confirm_save",
    )
    can_save = bool(reviewer.strip() and confirmed)
    st.caption("Для збереження в Inbox заповніть ім'я рецензента та встановіть прапорець підтвердження.")
    if st.button("Зберегти в Obsidian (Inbox)", disabled=not can_save, key="save_obsidian_btn"):
        try:
            saved_path = service.save_scene(run, reviewer)
            st.success(f"Збережено в Obsidian: `{saved_path}`")
        except Exception as exc:
            st.error(f"Не вдалося зберегти: {exc}")

    rating = st.feedback("thumbs", key=f"feedback_{run.run_id}")
    if rating is not None:
        service.rate(run.run_id, int(rating))
        st.toast("Оцінку збережено")


def _render_history_tab(service: WorkbenchService) -> None:
    summary = service.store.summary()
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Усього запусків", summary["total_runs"])
    m2.metric("Середній час, с", f"{summary['avg_seconds']:.2f}")
    m3.metric("Усього токенів", summary["total_tokens"])
    m4.metric("Схвалено", f"{summary['approval_rate'] * 100:.0f}%")

    rows = service.store.list(limit=200)
    if not rows:
        st.info("Історія запусків поки порожня.")
        return

    df = pd.DataFrame(rows)
    display_cols = [
        col
        for col in [
            "id",
            "kind",
            "created",
            "input",
            "llm_calls",
            "tokens",
            "seconds",
            "stop_reason",
            "rating",
            "saved_path",
        ]
        if col in df.columns
    ]
    st.dataframe(df[display_cols], use_container_width=True)

    csv_bytes = df[display_cols].to_csv(index=False).encode("utf-8")
    st.download_button(
        "Експорт CSV",
        data=csv_bytes,
        file_name="runs_export.csv",
        mime="text/csv",
    )


def main() -> None:
    """Entry point for the Streamlit workbench UI."""
    st.set_page_config(
        page_title="Робоче місце наративного дизайнера",
        layout="wide",
    )
    _init_session_state()
    service = get_service()

    st.title("Робоче місце наративного дизайнера")

    tab_kb, tab_team, tab_history = st.tabs(
        ["Питання до бази знань", "Команда агентів", "Історія і метрики"]
    )
    with tab_kb:
        _render_kb_tab(service)
    with tab_team:
        _render_team_tab(service)
    with tab_history:
        _render_history_tab(service)

    st.sidebar.title("Робоче місце розробника")
    st.sidebar.markdown("**Етап ЖЦ ПЗ:** проєктування")
    st.sidebar.metric(
        "Запусків команди в сесії",
        f"{st.session_state['team_runs']} / {MAX_TEAM_RUNS}",
    )
    st.sidebar.markdown(f"**Obsidian Vault:** `{service.vault_name}`")


main()
