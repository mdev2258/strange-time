#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "MapData.h"
#include "BigMap.generated.h"

/**
 * The big map (the Godot game's map_view.gd), GTA-style: fills the screen, north up, starting on
 * you. UMapUI::ToggleBigMap opens it (and pauses the game); Esc or M closes it.
 *   Pan: drag, or WASD / arrows. Zoom: mouse wheel (towards the cursor) or +/-.
 *   Waypoint: right-click, double-click or Enter drops one where the cursor is, snapped to the
 *   nearest road; do it on the flag again to remove it. The sat nav draws the way there, here
 *   and on the radar. Hover over a dot for its name.
 */
UCLASS()
class STRANGETIME_API UBigMap : public UUserWidget
{
	GENERATED_BODY()

public:
	UBigMap(const FObjectInitializer& ObjectInitializer);

	/** Centre on the player. Call after AddToViewport. */
	void Open();

	virtual void NativeTick(const FGeometry& MyGeometry, float InDeltaTime) override;
	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
	virtual FReply NativeOnMouseButtonDown(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply NativeOnMouseButtonDoubleClick(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply NativeOnMouseButtonUp(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply NativeOnMouseMove(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply NativeOnMouseWheel(const FGeometry& G, const FPointerEvent& E) override;
	virtual FReply NativeOnKeyDown(const FGeometry& G, const FKeyEvent& E) override;
	virtual FReply NativeOnKeyUp(const FGeometry& G, const FKeyEvent& E) override;

private:
	FVector2f ToWorld(const FVector2f& Screen) const { return Centre + (Screen - ViewSize * 0.5f) / Scale; }
	FVector2f ToScreen(const FVector2f& World) const { return ViewSize * 0.5f + (World - Centre) * Scale; }
	float MinScale() const;
	float MaxScale() const;
	void Zoom(float Factor, const FVector2f& Anchor);
	void ToggleWaypoint();

	TSharedPtr<const FMapData> Data;
	TSharedPtr<FSlateRoundedBoxBrush> Disc;   // filled circles; no default constructor
	FVector2f Centre = FVector2f::ZeroVector;      // level cm in the middle of the screen
	float Scale = 0.f;                             // px per cm
	float WantScale = 0.f;
	FVector2f ZoomAnchor = FVector2f::ZeroVector;  // screen point that stays put while zooming
	FVector2f ViewSize = FVector2f(1920.f, 1080.f);
	FVector2f Cursor = FVector2f::ZeroVector;
	bool bDragging = false;
	float DragMoved = 0.f;
	TSet<FKey> Down;
};
