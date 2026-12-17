#include "Minimap.h"
#include "MapUI.h"

#include "Engine/World.h"
#include "Fonts/FontMeasure.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/PlayerController.h"
#include "Camera/PlayerCameraManager.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"

namespace
{
// The part of segment A-B inside the circle of radius R round the origin, or false if none.
bool ClipToCircle(FVector2f A, FVector2f B, float R, FVector2f& OutA, FVector2f& OutB)
{
	const FVector2f D = B - A;
	const float a = FVector2f::DotProduct(D, D);
	if (a < 1e-6f)
	{
		return false;
	}
	const float b = 2.f * FVector2f::DotProduct(A, D);
	const float c = FVector2f::DotProduct(A, A) - R * R;
	const float Disc = b * b - 4.f * a * c;
	if (Disc < 0.f)
	{
		return false;
	}
	const float Sq = FMath::Sqrt(Disc);
	const float T0 = FMath::Max((-b - Sq) / (2.f * a), 0.f);
	const float T1 = FMath::Min((-b + Sq) / (2.f * a), 1.f);
	if (T0 >= T1)
	{
		return false;
	}
	OutA = A + D * T0;
	OutB = A + D * T1;
	return true;
}
}

UMinimap::UMinimap(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	// A round brush: half the height rounds a square widget into a circle.
	Disc = MakeShared<FSlateRoundedBoxBrush>(FLinearColor(0.03f, 0.035f, 0.04f, 0.92f), FLinearColor(0.f, 0.f, 0.f, 0.95f), 3.f);
	Disc->OutlineSettings.RoundingType = ESlateBrushRoundingType::HalfHeightRadius;
}

void UMinimap::NativeConstruct()
{
	Super::NativeConstruct();
	if (UMapUI* UI = GetWorld()->GetSubsystem<UMapUI>())
	{
		UI->Radar = this;
	}
}

int32 UMinimap::NativePaint(const FPaintArgs& Args, const FGeometry& G, const FSlateRect& Cull,
	FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bParentEnabled) const
{
	Layer = Super::NativePaint(Args, G, Cull, Out, Layer, Style, bParentEnabled);
	const APlayerController* PC = GetOwningPlayer();
	if (!PC || !PC->PlayerCameraManager)
	{
		return Layer;
	}
	if (!Data.IsValid())
	{
		Data = FMapData::Get(Area.IsEmpty() ? FMapData::AreaForMap(GetWorld()->GetMapName()) : Area);
	}

	// Where we are and which way we look (the camera's, which the player steers).
	const AActor* Body = PC->GetPawnOrSpectator();
	const FVector Pos = Body ? Body->GetActorLocation() : PC->PlayerCameraManager->GetCameraLocation();
	const float Yaw = FMath::DegreesToRadians(PC->PlayerCameraManager->GetCameraRotation().Yaw);
	const FVector2f Centre(Pos.X, Pos.Y);
	const FVector2f Fwd(FMath::Cos(Yaw), FMath::Sin(Yaw));
	const FVector2f Right(-Fwd.Y, Fwd.X);

	const bool bFast = Body && Body->GetVelocity().Size2D() > 900.f;
	Range = FMath::FInterpTo(Range, (bDriving || bFast) ? RangeDriving : RangeOnFoot, FApp::GetDeltaTime(), 2.f);

	const FVector2f Size = G.GetLocalSize();
	const float R = FMath::Min(Size.X, Size.Y) * 0.5f;
	const FVector2f C = Size * 0.5f;
	const float Scale = R / Range;       // px per cm
	const float Inner = R - 3.f;         // inside the rim

	// Level cm to radar px, relative to the centre of the radar.
	auto ToRadar = [&](const FVector2f& W)
	{
		const FVector2f Rel = (W - Centre) * Scale;
		return FVector2f(FVector2f::DotProduct(Rel, Right), -FVector2f::DotProduct(Rel, Fwd));
	};
	auto Line = [&](int32 L, FVector2f A, FVector2f B, const FLinearColor& Col, float Thickness)
	{
		FVector2f P, Q;
		if (ClipToCircle(A, B, Inner, P, Q))
		{
			FSlateDrawElement::MakeLines(Out, L, G.ToPaintGeometry(), TArray<FVector2f>{C + P, C + Q},
				ESlateDrawEffect::None, Col, true, Thickness);
		}
	};
	// One Slate element for a line wholly inside the disc (most of them), clipped segment by segment
	// for the few that cross the rim: hundreds of walls a frame would be slow as separate elements.
	auto PolyLine = [&](int32 L, const TArray<FVector2f>& Pts, bool bClosed, const FLinearColor& Col, float Thickness)
	{
		TArray<FVector2f> Px;
		Px.Reserve(Pts.Num() + 1);
		bool bInside = true;
		for (const FVector2f& W : Pts)
		{
			const FVector2f P = ToRadar(W);
			bInside &= P.SizeSquared() < Inner * Inner;
			Px.Add(P);
		}
		if (bClosed && Px.Num() > 1)
		{
			Px.Add(FVector2f(Px[0]));   // a copy: adding an array's own element asserts
		}
		if (bInside)
		{
			for (FVector2f& P : Px)
			{
				P += C;
			}
			FSlateDrawElement::MakeLines(Out, L, G.ToPaintGeometry(), Px, ESlateDrawEffect::None, Col, true, Thickness);
			return;
		}
		for (int32 i = 0; i + 1 < Px.Num(); ++i)
		{
			Line(L, Px[i], Px[i + 1], Col, Thickness);
		}
	};

	FSlateDrawElement::MakeBox(Out, Layer, G.ToPaintGeometry(), Disc.Get(), ESlateDrawEffect::None, FLinearColor(0.03f, 0.035f, 0.04f, 0.92f));

	if (Data.IsValid())
	{
		// Buildings first (outlines: a filled polygon wants triangulating), then the roads over them.
		const FLinearColor Wall(0.26f, 0.29f, 0.33f);
		for (const FMapBuilding& B : Data->Buildings)
		{
			if (FVector2f::Distance(B.Centre, Centre) < Range + B.Radius)
			{
				PolyLine(Layer + 1, B.Ring, true, Wall, 1.f);
			}
		}
		const FLinearColor Tarmac(0.74f, 0.75f, 0.77f);
		if (RoadBounds.Num() != Data->Roads.Num())
		{
			RoadBounds.Reset();
			for (const FMapRoad& Road : Data->Roads)
			{
				FBox2f Box(ForceInit);
				for (const FVector2f& P : Road.Points)
				{
					Box += P;
				}
				const FVector2f Mid = Box.bIsValid ? Box.GetCenter() : FVector2f::ZeroVector;
				RoadBounds.Add(FVector3f(Mid.X, Mid.Y, Box.bIsValid ? Box.GetExtent().Size() + Road.WidthCm : 0.f));
			}
		}
		for (int32 R2 = 0; R2 < Data->Roads.Num(); ++R2)
		{
			const FMapRoad& Road = Data->Roads[R2];
			if (FVector2f::Distance(FVector2f(RoadBounds[R2].X, RoadBounds[R2].Y), Centre) > Range + RoadBounds[R2].Z)
			{
				continue;   // wholly off the radar
			}
			PolyLine(Layer + 2, Road.Points, false, Tarmac, FMath::Clamp(Road.WidthCm * Scale, 1.5f, 8.f));
		}
	}

	// The route, then where it's going: a diamond, or pinned to the rim in its direction.
	const UMapUI* UI = GetWorld()->GetSubsystem<UMapUI>();
	const FLinearColor RouteColour = UI ? UI->ActiveColour() : FLinearColor::White;
	if (UI)
	{
		PolyLine(Layer + 3, UI->ActiveRoute(), false, RouteColour, 3.f);
	}
	auto Pin = [&](const FVector2f& W, float Inset) -> FVector2f
	{
		FVector2f P = ToRadar(W);
		const float Len = P.Size();
		return Len > Inner - Inset ? P * ((Inner - Inset) / Len) : P;
	};
	auto Diamond = [&](FVector2f At, float S, const FLinearColor& Col)
	{
		FSlateDrawElement::MakeLines(Out, Layer + 4, G.ToPaintGeometry(),
			TArray<FVector2f>{C + At + FVector2f(0, -S), C + At + FVector2f(S, 0), C + At + FVector2f(0, S),
				C + At + FVector2f(-S, 0), C + At + FVector2f(0, -S)},
			ESlateDrawEffect::None, Col, true, 3.f);
	};
	if (UI && UI->ActiveWaypoint())
	{
		Diamond(Pin(*UI->ActiveWaypoint(), 8.f), 7.f, RouteColour);
	}
	const bool bBlink = FMath::Fmod(FPlatformTime::Seconds(), 0.5) < 0.25;
	if (UI)
	{
		for (const FMapBlip& B : UI->Blips)
		{
			const FLinearColor Col = B.bFlash ? (bBlink ? FLinearColor(1.f, 0.1f, 0.1f) : FLinearColor(0.2f, 0.4f, 1.f)) : B.Colour;
			Diamond(Pin(B.At, 5.f), 4.f, Col);
		}
	}

	// You: an arrow, always pointing up.
	FSlateDrawElement::MakeLines(Out, Layer + 5, G.ToPaintGeometry(),
		TArray<FVector2f>{C + FVector2f(0, -10), C + FVector2f(7, 8), C + FVector2f(0, 4), C + FVector2f(-7, 8), C + FVector2f(0, -10)},
		ESlateDrawEffect::None, FLinearColor::White, true, 2.5f);

	// N, where north is.
	const FVector2f N = ToRadar(Centre + FVector2f(0.f, -Range)).GetSafeNormal() * (R - 12.f);
	FSlateDrawElement::MakeText(Out, Layer + 5, G.ToPaintGeometry(FVector2f(16.f, 16.f), FSlateLayoutTransform(C + N - FVector2f(5.f, 8.f))),
		FString(TEXT("N")), FCoreStyle::GetDefaultFontStyle("Bold", 12), ESlateDrawEffect::None, FLinearColor(1.f, 0.35f, 0.3f));

	return Layer + 6;
}
