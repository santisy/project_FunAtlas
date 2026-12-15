/* The report pane keeps the original response available alongside the independent result. */
const check = !draft && side(id).decisionCheck;
if (check?.conflict) {
  const original = div("original-review");
  advice(original, run.critique);
  card.append(heading("What the buttons actually did"),
    para(check.summary, "highlight decision-check"),
    para(check.correction, "warning"),
    fold("Inspect every final click", raw(check.choices)),
    fold("Original model feedback · disputed", original));
} else {
  advice(card, run.critique);
}
