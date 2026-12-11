// The card that shows the last answer.
// The text is what the app said; below it, the details that explain it.

export default function Answer({ answer, t, onRepeat }) {
  if (!answer) {
    return (
      <section className="answer answer-empty">
        <p>{t.answerEmpty}</p>
      </section>
    );
  }

  return (
    <section className="answer" aria-labelledby="answer-title">
      <header className="answer-top">
        <h2 id="answer-title">{t.answerTitle}</h2>
        <button className="chip-button" onClick={onRepeat}>🔁 {t.repeat}</button>
      </header>

      <div className="answer-main">
        <img className="answer-photo" src={answer.photo} alt={t.photoAlt} />
        <p className="answer-text" lang={answer.language}>{answer.text}</p>
      </div>

      {answer.command === "identify" && <Labels labels={answer.labels} />}
      {answer.command === "read_date" && answer.date && <DateDetails answer={answer} t={t} />}
      {answer.command === "check_fruit" && answer.condition && <FruitDetails answer={answer} t={t} />}
    </section>
  );
}

/** Command 1: what Rekognition saw, with its confidence. */
function Labels({ labels }) {
  return (
    <ul className="chips">
      {labels.map((label) => (
        <li key={label.name} className="chip">
          {label.name} <b>{Math.round(label.confidence)}%</b>
        </li>
      ))}
    </ul>
  );
}

/** Command 2: the date, how far it is, and which service read it. */
function DateDetails({ answer, t }) {
  const days = answer.days_left;
  const urgency = days < 0 ? "bad" : days <= 3 ? "doubtful" : "good";
  const date = new Date(`${answer.date}T00:00`).toLocaleDateString(t.speechLang, {
    day: "numeric", month: "long", year: "numeric",
  });
  return (
    <div className="details">
      <p className="big-value">{date}</p>
      <ul className="chips">
        <li className={`chip tone-${urgency}`}>{t.daysLeft(days)}</li>
        {!answer.certain && <li className="chip tone-doubtful">⚠ {t.unsure}</li>}
      </ul>
      <p className="note">{t.source[answer.source]}</p>
    </div>
  );
}

/** Command 3: the fuzzy verdict and everything that led to it. */
function FruitDetails({ answer, t }) {
  const { inputs } = answer;
  return (
    <div className="details">
      <div className="verdict">
        <span className={`badge tone-${answer.condition}`}>{t.condition[answer.condition]}</span>
        <Bar label={t.score} value={answer.score} max={100} tone={answer.condition} />
      </div>

      <details>
        <summary>{t.why}</summary>

        <Bar label={t.inputs.ripeness} value={inputs.ripeness} max={10} />
        <Bar label={t.inputs.damage} value={inputs.damage} max={10} />
        {inputs.dark_area === null
          ? <p className="note">{t.inputs.dark_area}: {t.notMeasured}</p>
          : <Bar label={t.inputs.dark_area} value={inputs.dark_area} max={100} unit="%" />}
        {inputs.rot_signs != null
          && <Bar label={t.inputs.rot_signs} value={inputs.rot_signs} max={100} unit="%" />}
        {inputs.mold && <p className="chip tone-bad">⚠ {t.mold}</p>}

        <h3>{t.observedTitle}</h3>
        <ul className="chips">
          {Object.entries(answer.observed).map(([name, value]) => (
            <li key={name} className="chip">
              {t.observed[name] ?? name}: <b>{t.values[value] ?? String(value)}</b>
            </li>
          ))}
        </ul>

        <h3>{t.rulesTitle}</h3>
        <ol className="rules">
          {answer.rules.map((item) => (
            <li key={item.rule}>
              <code>{item.rule}</code> <b>{item.strength.toFixed(2)}</b>
            </li>
          ))}
        </ol>
      </details>
    </div>
  );
}

/** A labelled bar, e.g. "Ripeness 6 / 10". */
function Bar({ label, value, max, unit = "", tone = "neutral" }) {
  const shown = Math.round(value * 10) / 10;
  return (
    <div className="bar">
      <span className="bar-label">
        {label} <b>{shown}{unit || ` / ${max}`}</b>
      </span>
      <span className="bar-track" role="meter" aria-label={label}
            aria-valuemin={0} aria-valuemax={max} aria-valuenow={shown}>
        <span className={`bar-fill tone-${tone}`} style={{ width: `${(value / max) * 100}%` }} />
      </span>
    </div>
  );
}
