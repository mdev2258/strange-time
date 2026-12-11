#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "MapData.h"
#include "Minimap.generated.h"

/**
 * The radar (the Godot game's minimap.gd): a round window onto the area's roads and buildings
 * that follows whoever you're playing and turns with the camera, so up is where you're looking.
 * Drawn straight from Data/<Area>.json, so no baked picture. On it: you (an arrow), the sat-nav
 * route and waypoint (pinned to the rim when off the edge), blips (the coppers flash red and blue)
 * and N for north. It zooms out when you're driving.
 *
 * Add it to the viewport from the HUD with a square size, e.g. 240 px at the bottom left:
 *   UMinimap* M = CreateWidget<UMinimap>(PC); M->AddToViewport(); M->SetDesiredSizeInViewport(FVector2D(240, 240));
 *   M->SetAnchorsInViewport(FAnchors(0, 1)); M->SetAlignmentInViewport(FVector2D(0, 1)); M->SetPositionInViewport(FVector2D(24, -24));
 * (st.Minimap 1 does that for a quick look.) GPS fills Route and Waypoint; the police add Blips.
 */
UCLASS()
class STRANGETIME_API UMinimap : public UUserWidget
{
	GENERATED_BODY()

public:
	UMinimap(const FObjectInitializer& ObjectInitializer);

	/** Which Data/<Area>.json to draw; empty: the one for the level's name. */
	UPROPERTY(EditAnywhere, Category = "Minimap")
	FString Area;

	/** cm from the centre to the rim. */
	UPROPERTY(EditAnywhere, Category = "Minimap")
	float RangeOnFoot = 11000.f;
	UPROPERTY(EditAnywhere, Category = "Minimap")
	float RangeDriving = 22000.f;

	/** Zoomed out for driving. Set by whoever knows; above 9 m/s it's assumed anyway. */
	bool bDriving = false;

	/** The sat-nav route, in level cm (X, Y), and what it's drawn in: yellow for a mission's, purple for your own. */
	TArray<FVector2f> Route;
	FLinearColor RouteColour = FLinearColor(1.f, 0.85f, 0.2f);
	TOptional<FVector2f> Waypoint;

	struct FBlip
	{
		FVector2f At;
		FLinearColor Colour = FLinearColor::White;
		bool bFlash = false;     // red and blue, like the coppers
	};
	TArray<FBlip> Blips;

	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	TSharedPtr<FSlateRoundedBoxBrush> Disc;    // no default constructor, so not a plain member
	// Paint is const but the radar eases its zoom and caches what it reads.
	mutable TSharedPtr<const FMapData> Data;
	mutable float Range = 11000.f;
};
