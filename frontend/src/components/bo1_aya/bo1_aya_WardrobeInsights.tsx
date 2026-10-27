import { useEffect, useState } from "react"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaInsightsAttribute,
  BO1AyaInsightsSeason,
  BO1AyaWardrobeInsights,
} from "../../types/bo1_aya_types"
import "./bo1_aya_WardrobeInsights.css"

const sections: { key: BO1AyaInsightsAttribute; label: string }[] = [
  { key: "category", label: "Catégories" },
  { key: "color", label: "Couleurs" },
  { key: "season", label: "Saisons" },
  { key: "style", label: "Styles" },
  { key: "pattern", label: "Motifs" },
]
const labels: Record<BO1AyaInsightsAttribute, string> = {
  category: "catégorie",
  color: "couleur",
  season: "saison",
  style: "style",
  pattern: "motif",
  sleeve_length: "manches",
  closure: "fermeture",
}
const pct = (value: number | null) =>
  value === null ? "Données insuffisantes" : `${Math.round(value * 100)} %`
const nice = (value: string) => value.replace(/_/g, " ")

function Distribution({
  title,
  values,
  known,
}: {
  title: string
  values: Record<string, number>
  known: number
}) {
  const entries = Object.entries(values).sort(
    (a, b) => b[1] - a[1] || a[0].localeCompare(b[0]),
  )
  return (
    <section className="bo1-aya-insights-card" aria-label={title}>
      <h3>{title}</h3>
      {entries.length === 0 ? (
        <p className="bo1-aya-insights-muted">Données insuffisantes</p>
      ) : (
        <ul className="bo1-aya-insights-bars">
          {entries.map(([name, count]) => (
            <li key={name}>
              <div className="bo1-aya-insights-bar-heading">
                <span>{nice(name)}</span>
                <strong>{count}</strong>
              </div>
              <div
                className="bo1-aya-insights-track"
                role="img"
                aria-label={`${nice(name)} : ${count} sur ${known} valeurs connues`}
              >
                <span
                  style={{ width: `${known ? (count / known) * 100 : 0}%` }}
                />
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function BO1AyaWardrobeInsights({
  revision,
}: {
  revision: number
}) {
  const [season, setSeason] = useState<BO1AyaInsightsSeason | "all">("all")
  const [reload, setReload] = useState(0)
  const [data, setData] = useState<BO1AyaWardrobeInsights | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const onFocus = () => setReload((value) => value + 1)
    window.addEventListener("focus", onFocus)
    return () => window.removeEventListener("focus", onFocus)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setError(null)
    setData(null)
    void bo1AyaWardrobeApi
      .getWardrobeInsights(
        season === "all" ? undefined : season,
        controller.signal,
      )
      .then((result) => {
        if (!controller.signal.aborted) setData(result)
      })
      .catch((failure) => {
        if (!controller.signal.aborted)
          setError(
            failure instanceof Error
              ? failure.message
              : "Statistiques BO1 indisponibles",
          )
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [season, reload, revision])

  const refresh = () => setReload((value) => value + 1)
  const dna = data?.dna
  const xray = data?.xray
  const predictedCounts =
    xray?.garment_quality.reduce<Partial<Record<BO1AyaInsightsAttribute, number>>>(
      (counts, garment) => {
        for (const attribute of garment.predicted_to_verify)
          counts[attribute] = (counts[attribute] ?? 0) + 1
        return counts
      },
      {},
    ) ?? {}
  const circumference = 2 * Math.PI * 45
  return (
    <section
      className="bo1-aya-insights"
      aria-labelledby="bo1-aya-insights-title"
    >
      <div className="bo1-aya-insights-hero">
        <div>
          <span className="bo1-aya-insights-kicker">
            BO1 Aya · Lecture du dressing
          </span>
          <h2 id="bo1-aya-insights-title">
            Mon dressing <em>en</em> bref
          </h2>
          <p>
            Une vue de vos vêtements enregistrés et de la qualité de leurs
            fiches.
          </p>
        </div>
        <div className="bo1-aya-insights-controls">
          <label htmlFor="bo1-aya-insights-season">Saison</label>
          <select
            id="bo1-aya-insights-season"
            value={season}
            onChange={(event) =>
              setSeason(event.target.value as BO1AyaInsightsSeason | "all")
            }
          >
            <option value="all">Toutes</option>
            <option value="spring">Printemps</option>
            <option value="summer">Été</option>
            <option value="autumn">Automne</option>
            <option value="winter">Hiver</option>
          </select>
          <button type="button" onClick={refresh} disabled={loading}>
            Actualiser
          </button>
        </div>
      </div>
      {loading ? (
        <p role="status" className="bo1-aya-insights-state">
          Chargement de votre dressing…
        </p>
      ) : error ? (
        <div role="alert" className="bo1-aya-insights-state">
          <p>{error}</p>
          <button type="button" onClick={refresh}>
            Réessayer
          </button>
        </div>
      ) : dna && xray ? (
        <>
          <div className="bo1-aya-insights-summary">
            <div className="bo1-aya-insights-total">
              <span>Pièces uniques actives</span>
              <strong>{dna.total_unique}</strong>
              <small>Comptées une seule fois</small>
            </div>
            <div className="bo1-aya-insights-ring-card">
              <svg
                viewBox="0 0 120 120"
                role="img"
                aria-label={`Complétude : ${pct(dna.overall_completeness_rate)}`}
              >
                <circle
                  cx="60"
                  cy="60"
                  r="45"
                  fill="none"
                  stroke="#efdde1"
                  strokeWidth="11"
                />
                <circle
                  cx="60"
                  cy="60"
                  r="45"
                  fill="none"
                  stroke="#831b47"
                  strokeWidth="11"
                  strokeLinecap="round"
                  strokeDasharray={`${circumference * (dna.overall_completeness_rate ?? 0)} ${circumference}`}
                  transform="rotate(-90 60 60)"
                />
              </svg>
              <div>
                <span>Complétude des fiches</span>
                <strong>{pct(dna.overall_completeness_rate)}</strong>
                <small>Attributs connus ÷ attributs applicables</small>
              </div>
            </div>
            <div className="bo1-aya-insights-total">
              <span>Valeurs inconnues ou manquantes</span>
              <strong>
                {Object.values(dna.coverage).reduce(
                  (sum, item) => sum + item.missing_or_unknown,
                  0,
                )}
              </strong>
              <small>Champs, pas vêtements uniques</small>
            </div>
            {dna.selected_season && (
              <div className="bo1-aya-insights-total">
                <span>Compatibles avec {nice(dna.selected_season)}</span>
                <strong>{dna.compatible_with_selected_season}</strong>
                <small>Inclut All Seasons, sans double compte</small>
              </div>
            )}
          </div>
          {dna.total_unique === 0 && (
            <p className="bo1-aya-insights-state">
              Votre dressing est vide. Ajoutez un vêtement pour voir sa
              composition.
            </p>
          )}
          <div className="bo1-aya-insights-columns">
            <div>
              <h3 className="bo1-aya-insights-section-title">La composition de mon dressing</h3>
              <div className="bo1-aya-insights-grid">
                {sections.map(({ key, label }) => (
                  <Distribution
                    key={key}
                    title={label}
                    values={dna.distributions[key]}
                    known={dna.coverage[key].known}
                  />
                ))}
              </div>
              <p className="bo1-aya-insights-note">
                All Seasons : {dna.all_seasons_count} · Les répartitions
                saisonnières ne sont pas un total de vêtements uniques.
              </p>
            </div>
            <div>
              <h3 className="bo1-aya-insights-section-title">Wardrobe Les fiches à compléter</h3>
              <div className="bo1-aya-insights-card bo1-aya-insights-xray">
                <div>
                  <span>Fiches avec attributs manquants</span>
                  <strong>{xray.missing_attribute_garments}</strong>
                </div>
                <div>
                  <span>Fiches avec prédictions à vérifier</span>
                  <strong>{xray.predicted_attribute_garments}</strong>
                </div>
                <div>
                  <span>Indexation non terminée</span>
                  <strong>{xray.non_indexed_garments}</strong>
                </div>
                <p>
                  Statuts SQLite : {xray.indexing_counts.indexed} indexé(s), {xray.indexing_counts.pending} en attente, {xray.indexing_counts.failed} en échec. Ce n’est pas une vérification Qdrant en temps réel.
                </p>
              </div>
              <div className="bo1-aya-insights-card">
                <h3>Attributs à compléter</h3>
                <ul className="bo1-aya-insights-missing">
                  {Object.entries(dna.coverage)
                    .filter(([, coverage]) => coverage.missing_or_unknown > 0)
                    .map(([key, coverage]) => (
                      <li key={key}>
                        <span>{labels[(key as BO1AyaInsightsAttribute)]}</span>
                        <strong>{coverage.missing_or_unknown}</strong>
                      </li>
                    ))}
                </ul>
                {!Object.values(dna.coverage).some(
                  (item) => item.missing_or_unknown > 0,
                ) && (
                  <p className="bo1-aya-insights-muted">
                    Aucune valeur manquante déclarée.
                  </p>
                )}
              </div>
              <div className="bo1-aya-insights-card">
                <h3>Prédictions à vérifier</h3>
                {Object.keys(predictedCounts).length ? (
                  <ul className="bo1-aya-insights-missing">
                    {Object.entries(predictedCounts).map(([key, count]) => (
                      <li key={key}>
                        <span>{labels[(key as BO1AyaInsightsAttribute)]}</span>
                        <strong>{count}</strong>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="bo1-aya-insights-muted">
                    Aucun attribut prédit signalé.
                  </p>
                )}
              </div>
              {xray.descriptive_concentrations.length > 0 && (
                <div className="bo1-aya-insights-card">
                  <h3>Concentrations descriptives</h3>
                  {xray.descriptive_concentrations.map((item) => (
                    <p key={`${item.attribute}:${item.value}`}>
                      {nice(item.value)} : {item.count}/{item.denominator}{" "}
                      {item.attribute === "category"
                        ? "catégories"
                        : "couleurs"}{" "}
                      connues ({pct(item.share)}).
                    </p>
                  ))}
                  <small>
                    Repère non calibré, pas un diagnostic de doublon.
                  </small>
                </div>
              )}
              <div className="bo1-aya-insights-card">
                <h3>Limites de cette lecture</h3>
                <p>Aucun doublon global n’est calculé ici.</p>
                <ul>
                  {xray.unavailable_information.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </>
      ) : null}
    </section>
  )
}
