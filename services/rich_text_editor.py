import streamlit as st


_HTML = """
<div class="editor-shell">
  <div class="toolbar" role="toolbar" aria-label="Mise en forme">
    <button type="button" data-command="bold" aria-label="Gras"><strong>G</strong></button>
    <button type="button" data-command="italic" aria-label="Italique"><em>I</em></button>
    <button type="button" data-command="underline" aria-label="Souligné"><u>S</u></button>
    <span class="divider" aria-hidden="true"></span>
    <button type="button" data-command="insertUnorderedList" aria-label="Liste à puces">• Liste</button>
    <button type="button" data-command="insertOrderedList" aria-label="Liste numérotée">1. Liste</button>
    <span class="divider" aria-hidden="true"></span>
    <button type="button" data-command="justifyLeft" aria-label="Aligner à gauche">Gauche</button>
    <button type="button" data-command="justifyCenter" aria-label="Centrer">Centrer</button>
    <button type="button" data-command="justifyRight" aria-label="Aligner à droite">Droite</button>
  </div>
  <div class="editor" data-role="editor" contenteditable="true" role="textbox"
       aria-label="Texte du modèle" aria-multiline="true"
       data-placeholder="Rédigez le texte et utilisez les variables affichées plus bas."></div>
</div>
"""

_CSS = """
.editor-shell {
  border: 1px solid var(--st-border-color, #c8d5e0);
  border-radius: 0.5rem;
  overflow: hidden;
  background: var(--st-background-color, #ffffff);
  color: var(--st-text-color, #183b56);
}
.toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  padding: 0.45rem;
  border-bottom: 1px solid var(--st-border-color, #c8d5e0);
  background: var(--st-secondary-background-color, #edf3f8);
}
.toolbar button {
  border: 1px solid transparent;
  border-radius: 0.35rem;
  padding: 0.25rem 0.5rem;
  background: transparent;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.toolbar button:hover, .toolbar button:focus-visible {
  border-color: var(--st-border-color, #c8d5e0);
  background: var(--st-background-color, #ffffff);
}
.divider {
  width: 1px;
  margin: 0.1rem 0.25rem;
  background: var(--st-border-color, #c8d5e0);
}
.editor {
  box-sizing: border-box;
  min-height: 18rem;
  padding: 0.9rem;
  outline: none;
  line-height: 1.55;
}
.editor:empty::before {
  content: attr(data-placeholder);
  color: #78899a;
  pointer-events: none;
}
.editor p { margin: 0 0 0.7rem; }
"""

_JS = """
export default function (component) {
  const { data, parentElement, setStateValue } = component
  const editor = parentElement.querySelector("[data-role='editor']")
  const toolbar = parentElement.querySelector(".toolbar")
  if (!editor || !toolbar) return

  const nextValue = String(data?.value ?? "")
  if (editor.innerHTML !== nextValue && !editor.matches(":focus")) {
    editor.innerHTML = nextValue
  }

  editor.oninput = () => setStateValue("value", editor.innerHTML)
  toolbar.onmousedown = (event) => {
    if (event.target.closest("button")) event.preventDefault()
  }
  toolbar.onclick = (event) => {
    const button = event.target.closest("button[data-command]")
    if (!button) return
    editor.focus()
    document.execCommand(button.dataset.command, false)
    setStateValue("value", editor.innerHTML)
  }
}
"""

_EDITOR = st.components.v2.component(
    "attestation_rich_text_editor",
    html=_HTML,
    css=_CSS,
    js=_JS,
)


def rich_text_editor(initial_value: str, *, key: str) -> str:
    component_state = st.session_state.get(key, {})
    value = component_state.get("value", initial_value)
    result = _EDITOR(
        key=key,
        data={"value": value},
        default={"value": value},
        on_value_change=lambda: None,
    )
    return value if result.value is None else result.value
