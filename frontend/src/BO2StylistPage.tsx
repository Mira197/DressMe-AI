import { Sparkles } from "lucide-react"
import { PageTitle } from "./components/shared"
import type { Look } from "./data"
import type { FavoriteOutfitBO2 } from "./favorites_types_bo2"
import type { OutfitItemBO2 } from "./stylist_types_bo2"
import type { TryOnItemBO2 as TryOnItem } from "./TryOnModal_bo2"
import { useStylist_bo2 } from "./useStylist_bo2"
import { OutfitCard_bo2 } from "./OutfitCard_bo2"
import { StylistChat_bo2 } from "./StylistChat_bo2"
import { StyleDna_bo2 } from "./StyleDna_bo2"

export function BO2StylistPage({
  saved,
  setSaved,
  savedFavorites,
  onToggleFavorite,
  tryOn,
  notify,
}: {
  saved: Look[]
  setSaved: (x: Look[]) => void
  savedFavorites?: FavoriteOutfitBO2[]
  onToggleFavorite?: (outfit: OutfitItemBO2) => Promise<void> | void
  tryOn: (x: TryOnItem) => void
  notify: (x: string) => void
}) {
  const {
    sessionId,
    messages,
    currentOccasion,
    selectedTab,
    isStylistPicks,
    displayedOccasion,
    outfits,
    activeOutfit,
    activeOutfitIndex,
    profile,
    loadingChat,
    loadingOutfits,
    error,
    selectTab,
    selectOccasion,
    setActiveOutfitIndex,
    sendMessage,
    startNewSession,
    refreshOccasion,
    saveProfile,
    savingProfile,
    profileSaveError,
  } = useStylist_bo2()

  const handleToggleSave = (look: Look) => {
    const exists = saved.some((x) => x.id === look.id)
    if (exists) {
      setSaved(saved.filter((x) => x.id !== look.id))
      notify("Outfit removed from saved looks")
    } else {
      setSaved([...saved, look])
      notify("Outfit saved to your collection")
    }
  }

  return (
    <div className="page">
      <PageTitle
        eyebrow="Personal AI Stylist"
        title="Your style. A little smarter."
        subtitle="Personalized outfits for EVERY occasion, curated from your wardrobe and style profile."
      />

      {/* Controls Header: Occasion Filter */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: "12px", marginBottom: "16px" }}>
        <div className="occasion-row" style={{ margin: 0, display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center" }}>
          {(["Casual", "Work", "University", "Evening"] as const).map((occ) => (
            <button
              type="button"
              className={selectedTab === occ ? "active" : ""}
              onClick={() => selectTab(occ)}
              key={occ}
            >
              {occ}
            </button>
          ))}
          <button
            type="button"
            className={selectedTab === "AI Stylist Picks" ? "active" : ""}
            onClick={() => selectTab("AI Stylist Picks")}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "6px",
              padding: "7px 14px",
              borderRadius: "20px",
              fontSize: "0.8rem",
              fontWeight: 600,
              cursor: "pointer",
              transition: "all 0.15s ease",
              border: selectedTab === "AI Stylist Picks" ? "1px solid var(--burgundy)" : "1px solid var(--border)",
              background: selectedTab === "AI Stylist Picks" ? "var(--burgundy)" : "#ffffff",
              color: selectedTab === "AI Stylist Picks" ? "#ffffff" : "var(--burgundy)",
              boxShadow: selectedTab === "AI Stylist Picks" ? "0 2px 8px rgba(65, 26, 43, 0.18)" : "none",
            }}
          >
            <Sparkles size={13} fill={selectedTab === "AI Stylist Picks" ? "#ffffff" : "none"} />
            AI Stylist Picks
          </button>
        </div>
      </div>

      {/* Stylist Grid: Featured Outfit Card (left) & Stylist Chat (right) */}
      <div className="stylist-layout">
        <OutfitCard_bo2
          outfits={outfits}
          activeOutfit={activeOutfit}
          activeOutfitIndex={activeOutfitIndex}
          onSelectOutfitIndex={setActiveOutfitIndex}
          occasion={displayedOccasion}
          loading={loadingOutfits}
          saved={saved}
          savedFavorites={savedFavorites}
          onToggleSave={handleToggleSave}
          onToggleFavorite={onToggleFavorite}
          onTryOn={tryOn}
          onRefresh={refreshOccasion}
          isStylistPicks={isStylistPicks}
          onShare={() => notify("Outfit link copied to clipboard")}
        />

        <StylistChat_bo2
          messages={messages}
          loading={loadingChat}
          error={error}
          sessionId={sessionId}
          onSendMessage={sendMessage}
          onNewSession={startNewSession}
        />
      </div>

      {/* Style DNA & Preferences Section */}
      <StyleDna_bo2 profile={profile} notify={notify} saveProfile={saveProfile} savingProfile={savingProfile ?? false} profileSaveError={profileSaveError ?? null} />
    </div>
  )
}


