"""Update App.tsx to include the catalog mode selector."""

with open('frontend/src/App.tsx', 'r', encoding='utf-8') as f:
    content = f.read()

target1 = """  const {
    sessionId,
    messages,
    currentOccasion,
    outfits,
    activeOutfit,
    activeOutfitIndex,
    profile,
    loadingChat,
    loadingOutfits,
    error,
    selectOccasion,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion,
  } = useStylist_bo2()"""

replacement1 = """  const {
    sessionId,
    messages,
    currentOccasion,
    catalogMode,
    outfits,
    activeOutfit,
    activeOutfitIndex,
    profile,
    loadingChat,
    loadingOutfits,
    error,
    selectOccasion,
    selectCatalogMode,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion,
  } = useStylist_bo2()"""

assert target1 in content, "target1 not found in App.tsx!"
content = content.replace(target1, replacement1, 1)

target2 = """      {/* Occasion Filter Row */}
      <div className="occasion-row">
        {(["Casual", "Work", "University", "Evening"] as const).map((occ) => (
          <button
            type="button"
            className={currentOccasion === occ ? "active" : ""}
            onClick={() => selectOccasion(occ)}
            key={occ}
          >
            {occ}
          </button>
        ))}
      </div>"""

replacement2 = """      {/* Controls Header: Occasion Filter & Catalog Mode Selector */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px", marginBottom: "16px" }}>
        <div className="occasion-row" style={{ margin: 0 }}>
          {(["Casual", "Work", "University", "Evening"] as const).map((occ) => (
            <button
              type="button"
              className={currentOccasion === occ ? "active" : ""}
              onClick={() => selectOccasion(occ)}
              key={occ}
            >
              {occ}
            </button>
          ))}
        </div>

        {/* Catalog Mode Selector */}
        <div
          className="catalog-mode-selector"
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: "4px",
            background: "var(--surface)",
            padding: "4px 6px",
            borderRadius: "24px",
            border: "1px solid var(--border)",
            boxShadow: "0 2px 8px rgba(65, 26, 43, 0.04)",
          }}
        >
          <span style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--taupe)", paddingLeft: "6px", paddingRight: "4px" }}>
            Catalog:
          </span>
          {([
            { id: "production", label: "Production (919)" },
            { id: "pilot_v2", label: "Pilot V2 (96)" },
            { id: "hybrid", label: "Hybrid" },
          ] as const).map((mode) => (
            <button
              key={mode.id}
              type="button"
              onClick={() => selectCatalogMode(mode.id)}
              style={{
                border: "none",
                background: catalogMode === mode.id ? "var(--burgundy)" : "transparent",
                color: catalogMode === mode.id ? "#ffffff" : "var(--wine)",
                fontSize: "0.75rem",
                fontWeight: catalogMode === mode.id ? 600 : 500,
                padding: "4px 10px",
                borderRadius: "16px",
                cursor: "pointer",
                transition: "all 0.15s ease",
              }}
            >
              {mode.label}
            </button>
          ))}
        </div>
      </div>"""

assert target2 in content, "target2 not found in App.tsx!"
content = content.replace(target2, replacement2, 1)

with open('frontend/src/App.tsx', 'w', encoding='utf-8') as f:
    f.write(content)

print("[OK] frontend/src/App.tsx successfully updated with catalog mode selector.")

