#include "HeatStars.h"

#include "HeatComponent.h"
#include "GameFramework/GameModeBase.h"
#include "Rendering/DrawElements.h"

int32 UHeatStars::NativePaint(const FPaintArgs& Args, const FGeometry& G, const FSlateRect& Cull,
	FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bParentEnabled) const
{
	int32 Level = 0;
	if (const UWorld* World = GetWorld())
	{
		if (const AGameModeBase* GM = World->GetAuthGameMode())
		{
			if (const UHeatComponent* Heat = GM->FindComponentByClass<UHeatComponent>())
			{
				Level = Heat->Heat;
			}
		}
	}
	// ponytail: concentric outlines stand in for a filled star; a texture or custom verts if it ever matters.
	for (int32 i = 0; i < UHeatComponent::MaxHeat; ++i)
	{
		const FVector2f C(22.f + i * 48.f, Height * 0.5f);
		const bool bOn = i < Level;
		const FLinearColor Col = bOn ? FLinearColor(1.f, 0.82f, 0.15f) : FLinearColor(0.f, 0.f, 0.f, 0.55f);
		const float Steps = bOn ? 9.f : 1.f;
		for (float S = 0.f; S < Steps; ++S)
		{
			const float R = 20.f * (1.f - S / 9.f);
			TArray<FVector2f> Pts;
			for (int32 k = 0; k <= 10; ++k)
			{
				const float A = -HALF_PI + k * PI / 5.f;
				const float Rad = (k % 2 == 0 ? R : R * 0.42f);
				Pts.Add(C + FVector2f(FMath::Cos(A), FMath::Sin(A)) * Rad);
			}
			FSlateDrawElement::MakeLines(Out, Layer, G.ToPaintGeometry(), Pts, ESlateDrawEffect::None, Col, true, bOn ? 2.5f : 3.f);
		}
		if (bOn)
		{
			// The dark rim round a lit star, so it reads on the sky.
			TArray<FVector2f> Rim;
			for (int32 k = 0; k <= 10; ++k)
			{
				const float A = -HALF_PI + k * PI / 5.f;
				Rim.Add(C + FVector2f(FMath::Cos(A), FMath::Sin(A)) * (k % 2 == 0 ? 21.5f : 9.f));
			}
			FSlateDrawElement::MakeLines(Out, Layer - 1, G.ToPaintGeometry(), Rim, ESlateDrawEffect::None, FLinearColor(0.f, 0.f, 0.f, 0.8f), true, 3.f);
		}
	}
	return Layer + 1;
}
