import { customerText } from "../../services/bo1_aya_englishCopy"
import { useEffect, useState } from "react"
import { bo1AyaWardrobeApi } from "../../services/bo1_aya_wardrobeApi"
import type {
  BO1AyaInsightsAttribute,
  BO1AyaInsightsSeason,
  BO1AyaWardrobeInsights,
} from "../../types/bo1_aya_types"
import "./bo1_aya_WardrobeInsights.css"
import { bo1AyaSeasonLabel } from "../../pages/bo1_aya_seasonPolicy"

const sections: { key: BO1AyaInsightsAttribute; label: string }[] = [
  { key: "category", label: "Categories" },
  { key: "color", label: "Colors" },
  { key: "season", label: "Seasons" },
  { key: "style", label: "Styles" },
  { key: "pattern", label: "Patterns" },
]
const labels: Record<BO1AyaInsightsAttribute, string> = {
  category: "category",
  color: "color",
  season: "season",
  style: "style",
  pattern: "pattern",
  sleeve_length: "sleeves",
  closure: "closure",
}
const pct = (value: number | null) =>
  value === null ? "Not enough information" : `${Math.round(value * 100)} %`
const nice = (value: string) => bo1AyaSeasonLabel(value).replace(/_/g, " ")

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
        <p className="bo1-aya-insights-muted">Not enough information</p>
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
                aria-label={`${nice(name)} : ${count} of ${known} valeurs connues`}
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
              : "Your wardrobe overview is unavailable",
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
            Your Wardrobe at a Glance
          </span>
          <h2 id="bo1-aya-insights-title">
            My Wardrobe <em>at a</em> glance
          </h2>
          <p>
            A summary of your saved items and the details worth reviewing.
          </p>
        </div>
        <div className="bo1-aya-insights-controls">
          <label htmlFor="bo1-aya-insights-season">Season</label>
          <select
            id="bo1-aya-insights-season"
            value={season}
            onChange={(event) =>
              setSeason(event.target.value as BO1AyaInsightsSeason | "all")
            }
          >
            <option value="all">All</option>
            <option value="spring">Spring</option>
            <option value="summer">Summer</option>
            <option value="autumn">Autumn</option>
            <option value="winter">Winter</option>
          </select>
          <button type="button" onClick={refresh} disabled={loading}>
            Refresh
          </button>
        </div>
      </div>
      {loading ? (
        <p role="status" className="bo1-aya-insights-state">
          Loading your wardrobe…
        </p>
      ) : error ? (
        <div role="alert" className="bo1-aya-insights-state">
          <p>{customerText(error)}</p>
          <button type="button" onClick={refresh}>
            Try Again
          </button>
        </div>
      ) : dna && xray ? (
        <>
          <div className="bo1-aya-insights-summary">
            <div className="bo1-aya-insights-total">
              <span>Active Items</span>
              <strong>{dna.total_unique}</strong>
              <small>Each item counted once</small>
            </div>
            <div className="bo1-aya-insights-ring-card">
              <svg
                viewBox="0 0 120 120"
                role="img"
                aria-label={`Details complete: ${pct(dna.overall_completeness_rate)}`}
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
                <span>Item Details</span>
                <strong>{pct(dna.overall_completeness_rate)}</strong>
                <small>Known details out of applicable details</small>
              </div>
            </div>
            <div className="bo1-aya-insights-total">
              <span>Unknown or missing details</span>
              <strong>
                {Object.values(dna.coverage).reduce(
                  (sum, item) => sum + item.missing_or_unknown,
                  0,
                )}
              </strong>
              <small>Individual fields, not separate items</small>
            </div>
            {dna.selected_season && (
              <div className="bo1-aya-insights-total">
                <span>Suitable for {nice(dna.selected_season)}</span>
                <strong>{dna.compatible_with_selected_season}</strong>
                <small>Includes All Seasons, counted once</small>
              </div>
            )}
          </div>
          {dna.total_unique === 0 && (
            <p className="bo1-aya-insights-state">
              Your wardrobe is empty. Add an item to see its overview.
            </p>
          )}
          <div className="bo1-aya-insights-columns">
            <div>
              <h3 className="bo1-aya-insights-section-title">My Wardrobe Overview</h3>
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
                All Seasons : {dna.all_seasons_count} · Seasonal counts may include the same item more than once.
              </p>
            </div>
            <div>
              <h3 className="bo1-aya-insights-section-title">Details to Complete</h3>
              <div className="bo1-aya-insights-card bo1-aya-insights-xray">
                <div>
                  <span>Items with Missing Details</span>
                  <strong>{xray.missing_attribute_garments}</strong>
                </div>
                <div>
                  <span>Items with suggestions to review</span>
                  <strong>{xray.predicted_attribute_garments}</strong>
                </div>
                <div>
                  <span>Visual Search Not Ready</span>
                  <strong>{xray.non_indexed_garments}</strong>
                </div>
                <p>
                  Recorded search status: {xray.indexing_counts.indexed} ready for search, {xray.indexing_counts.pending} pending, {xray.indexing_counts.failed} unavailable. Search availability may have changed.
                </p>
              </div>
              <div className="bo1-aya-insights-card">
                <h3>Missing Details</h3>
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
                    No missing values were reported.
                  </p>
                )}
              </div>
              <div className="bo1-aya-insights-card">
                <h3>Suggestions to Review</h3>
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
                    No unconfirmed suggestions were reported.
                  </p>
                )}
              </div>
              {xray.descriptive_concentrations.length > 0 && (
                <div className="bo1-aya-insights-card">
                  <h3>Wardrobe Highlights</h3>
                  {xray.descriptive_concentrations.map((item) => (
                    <p key={`${item.attribute}:${item.value}`}>
                      {nice(item.value)} : {item.count}/{item.denominator}{" "}
                      {item.attribute === "category"
                        ? "categories"
                        : "couleurs"}{" "}
                      known ({pct(item.share)}).
                    </p>
                  ))}
                  <small>
                    A general guide, not a duplicate assessment.
                  </small>
                </div>
              )}
              <div className="bo1-aya-insights-card">
                <h3>About This Overview</h3>
                <p>No wardrobe-wide duplicate check is included here.</p>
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
