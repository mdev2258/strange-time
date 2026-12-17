#pragma once

#include "CoreMinimal.h"
#include "Blueprint/UserWidget.h"
#include "HeatStars.generated.h"

/**
 * The wanted stars, top right: three outlines, filled gold for each level of heat. It draws
 * itself from the game mode's UHeatComponent, so there's no Blueprint behind it. The player
 * controller adds it to the viewport next to the minimap.
 */
UCLASS()
class STRANGETIME_API UHeatStars : public UUserWidget
{
	GENERATED_BODY()

public:
	static constexpr float Width = 150.f;
	static constexpr float Height = 44.f;

	virtual int32 NativePaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;
};
