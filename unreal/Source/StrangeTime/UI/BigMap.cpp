#include "BigMap.h"

#include "MapUI.h"
#include "GameFramework/PlayerController.h"

#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/DrawElements.h"
#include "Styling/CoreStyle.h"

namespace
{
const float PanSpeed = 900.f;     // screen px a second, keys
const float ZoomStep = 1.3f;
}

UBigMap::UBigMap(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SetIsFocusable(true);
	Disc = MakeShared<FSlateRoundedBoxBrush>(FLinearColor::White, 1000.f);
}

float UBigMap::MinScale() const
{
	const FVector2f Size = Data.IsValid() ? Data->Bounds.GetSize() : FVector2f(100000.f, 100000.f);
	return FMath::Min(ViewSize.X / Size.X, ViewSize.Y / Size.Y) * 0.95f;
}

float UBigMap::MaxScale() const
{
	return ViewSize.Y / 10000.f;      // 100 m top to bottom
}

void UBigMap::Open()
{
	UMapUI* UI = GetWorld()->GetSubsystem<UMapUI>();
	Data = UI->GetData();
	FVector2f Fwd;
	if (!UMapUI::GetViewer(GetWorld(), Centre, Fwd) && Data.IsValid())
	{
		Centre = Data->Bounds.GetCenter();
	}
	Scale = WantScale = ViewSize.Y / 90000.f;     // about 900 m top to bottom
	Cursor = ViewSize * 0.5f;
}

void UBigMap::Zoom(float Factor, const FVector2f& Anchor)
{
	WantScale = FMath::Clamp(WantScale * Factor, MinScale(), MaxScale());
	ZoomAnchor = Anchor;
}

void UBigMap::ToggleWaypoint()
{
	UMapUI* UI = GetWorld()->GetSubsystem<UMapUI>();
	if (const TOptional<FVector2f> W = UI->GetUserWaypoint())
	{
		if (FVector2f::Distance(ToScreen(*W), Cursor) < 24.f)
		{
			UI->SetUserWaypoint({});
			return;
		}
	}
	UI->SetUserWaypoint(ToWorld(Cursor));
}

void UBigMap::NativeTick(const FGeometry& G, float Dt)
{
	Super::NativeTick(G, Dt);
	ViewSize = G.GetLocalSize();

	// The map pauses the game with UI-only input, so if focus slips away (alt-tab, a click on the
	// window frame) nothing else can hear M or Esc and you're stuck in it: take it back.
	if (APlayerController* PC = GetOwningPlayer(); PC && !HasUserFocus(PC))
	{
		SetUserFocus(PC);
	}

	FVector2f Pan = FVector2f::ZeroVector;
	Pan.X += (Down.Contains(EKeys::D) || Down.Contains(EKeys::Right)) - (Down.Contains(EKeys::A) || Down.Contains(EKeys::Left));
	Pan.Y += (Down.Contains(EKeys::S) || Down.Contains(EKeys::Down)) - (Down.Contains(EKeys::W) || Down.Contains(EKeys::Up));
	if (!Pan.IsNearlyZero())
	{
		Centre += Pan * PanSpeed * Dt / Scale;
	}

	// Smooth zoom, keeping the world point under the anchor still.
	if (FMath::Abs(WantScale - Scale) > Scale * 0.0005f)
	{
		const FVector2f W = ToWorld(ZoomAnchor);
		Scale = FMath::Lerp(Scale, WantScale, 1.f - FMath::Exp(-14.f * Dt));
		Centre += W - ToWorld(ZoomAnchor);
	}

	// Don't let the map wander off the screen.
	if (Data.IsValid())
	{
		const FVector2f Half = ViewSize * 0.5f / Scale;
		const FVector2f Lo = Data->Bounds.Min + Half * 0.2f;
		const FVector2f Hi = Data->Bounds.Max - Half * 0.2f;
		Centre.X = FMath::Clamp(Centre.X, FMath::Min(Lo.X, Hi.X), FMath::Max(Lo.X, Hi.X));
		Centre.Y = FMath::Clamp(Centre.Y, FMath::Min(Lo.Y, Hi.Y), FMath::Max(Lo.Y, Hi.Y));
	}
}

FReply UBigMap::NativeOnMouseButtonDown(const FGeometry& G, const FPointerEvent& E)
{
	if (APlayerController* PC = GetOwningPlayer())
	{
		SetUserFocus(PC);   // a click gives it focus back, too
	}
	Cursor = G.AbsoluteToLocal(E.GetScreenSpacePosition());
	if (E.GetEffectingButton() == EKeys::RightMouseButton)
	{
		ToggleWaypoint();
	}
	else if (E.GetEffectingButton() == EKeys::LeftMouseButton)
	{
		bDragging = true;
		DragMoved = 0.f;
	}
	return FReply::Handled();
}

FReply UBigMap::NativeOnMouseButtonDoubleClick(const FGeometry& G, const FPointerEvent& E)
{
	Cursor = G.AbsoluteToLocal(E.GetScreenSpacePosition());
	if (E.GetEffectingButton() == EKeys::LeftMouseButton && DragMoved < 6.f)
	{
		ToggleWaypoint();
	}
	return FReply::Handled();
}

FReply UBigMap::NativeOnMouseButtonUp(const FGeometry&, const FPointerEvent& E)
{
	if (E.GetEffectingButton() == EKeys::LeftMouseButton)
	{
		bDragging = false;
	}
	return FReply::Handled();
}

FReply UBigMap::NativeOnMouseMove(const FGeometry& G, const FPointerEvent& E)
{
	const FVector2f Now = G.AbsoluteToLocal(E.GetScreenSpacePosition());
	if (bDragging)
	{
		Centre -= (Now - Cursor) / Scale;
		DragMoved += (Now - Cursor).Size();
	}
	Cursor = Now;
	return FReply::Handled();
}

FReply UBigMap::NativeOnMouseWheel(const FGeometry& G, const FPointerEvent& E)
{
	Cursor = G.AbsoluteToLocal(E.GetScreenSpacePosition());
	Zoom(E.GetWheelDelta() > 0.f ? ZoomStep : 1.f / ZoomStep, Cursor);
	return FReply::Handled();
}

FReply UBigMap::NativeOnKeyDown(const FGeometry&, const FKeyEvent& E)
{
	const FKey Key = E.GetKey();
	Down.Add(Key);
	if (E.IsRepeat())
	{
		return FReply::Handled();
	}
	if (Key == EKeys::M || Key == EKeys::Escape)
	{
		GetWorld()->GetSubsystem<UMapUI>()->ToggleBigMap();
	}
	else if (Key == EKeys::Enter || Key == EKeys::Gamepad_FaceButton_Bottom)
	{
		ToggleWaypoint();
	}
	else if (Key == EKeys::Equals || Key == EKeys::Add)
	{
		Zoom(ZoomStep, ViewSize * 0.5f);
	}
	else if (Key == EKeys::Hyphen || Key == EKeys::Subtract)
	{
		Zoom(1.f / ZoomStep, ViewSize * 0.5f);
	}
	return FReply::Handled();
}

FReply UBigMap::NativeOnKeyUp(const FGeometry&, const FKeyEvent& E)
{
	Down.Remove(E.GetKey());
	return FReply::Handled();
}

int32 UBigMap::NativePaint(const FPaintArgs& Args, const FGeometry& G, const FSlateRect& Cull,
	FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle& Style, bool bParentEnabled) const
{
	Layer = Super::NativePaint(Args, G, Cull, Out, Layer, Style, bParentEnabled);
	const UMapUI* UI = GetWorld()->GetSubsystem<UMapUI>();
	if (!Data.IsValid() || !UI || Scale <= 0.f)
	{
		return Layer;
	}
	const FVector2f Size = G.GetLocalSize();
	const FVector2f Half = Size * 0.5f / Scale;
	const FBox2f View(Centre - Half, Centre + Half);

	const FSlateBrush* White = FCoreStyle::Get().GetBrush("GenericWhiteBox");
	auto Fill = [&](int32 L, FVector2f At, FVector2f Sz, const FLinearColor& Col)
	{
		FSlateDrawElement::MakeBox(Out, L, G.ToPaintGeometry(Sz, FSlateLayoutTransform(At)), White, ESlateDrawEffect::None, Col);
	};
	auto Dot = [&](int32 L, FVector2f At, float R, const FLinearColor& Col)
	{
		FSlateDrawElement::MakeBox(Out, L, G.ToPaintGeometry(FVector2f(R * 2.f), FSlateLayoutTransform(At - FVector2f(R))),
			Disc.Get(), ESlateDrawEffect::None, Col);
	};
	auto Lines = [&](int32 L, const TArray<FVector2f>& Pts, const FLinearColor& Col, float Thickness)
	{
		FSlateDrawElement::MakeLines(Out, L, G.ToPaintGeometry(), Pts, ESlateDrawEffect::None, Col, true, Thickness);
	};
	const FSlateFontInfo Regular = FCoreStyle::GetDefaultFontStyle("Regular", 17);
	auto Text = [&](int32 L, FVector2f At, const FString& T, const FSlateFontInfo& Font, const FLinearColor& Col)
	{
		FSlateDrawElement::MakeText(Out, L, G.ToPaintGeometry(FVector2f(600.f, 60.f), FSlateLayoutTransform(At)), T, Font,
			ESlateDrawEffect::None, Col);
	};
	auto Width = [&](const FString& T, const FSlateFontInfo& Font)
	{
		return FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(T, Font).X;
	};

	Fill(Layer, FVector2f::ZeroVector, Size, FLinearColor(0.07f, 0.08f, 0.1f));

	// Buildings as outlines, roads over them: a dark edge first, then the tarmac, so junctions join up.
	const FLinearColor Wall(0.22f, 0.25f, 0.29f);
	for (const FMapBuilding& B : Data->Buildings)
	{
		if (!View.Intersect(FBox2f(B.Centre - FVector2f(B.Radius), B.Centre + FVector2f(B.Radius))))
		{
			continue;
		}
		TArray<FVector2f> Px;
		Px.Reserve(B.Ring.Num() + 1);
		for (const FVector2f& W : B.Ring)
		{
			Px.Add(ToScreen(W));
		}
		if (Px.Num() > 1)
		{
			Px.Add(FVector2f(Px[0]));
		}
		Lines(Layer + 1, Px, Wall, 1.f);
	}
	auto RoadPx = [&](const FMapRoad& R, TArray<FVector2f>& Px) -> bool
	{
		FBox2f Box(ForceInit);
		Px.Reset();
		for (const FVector2f& W : R.Points)
		{
			Box += W;
			Px.Add(ToScreen(W));
		}
		return View.Intersect(Box);
	};
	TArray<FVector2f> Px;
	for (int32 Pass = 0; Pass < 2; ++Pass)
	{
		for (const FMapRoad& R : Data->Roads)
		{
			if (!RoadPx(R, Px))
			{
				continue;
			}
			const float W = FMath::Clamp(R.WidthCm * Scale, 2.f, 70.f);
			const bool bMajor = R.Type == TEXT("primary") || R.Type == TEXT("secondary");
			Lines(Layer + 2 + Pass, Px, Pass == 0 ? FLinearColor(0.02f, 0.025f, 0.03f) : (bMajor ? FLinearColor(0.95f, 0.82f, 0.55f) : FLinearColor(0.78f, 0.8f, 0.83f)),
				Pass == 0 ? W + 3.f : W);
		}
	}

	// The sat-nav route.
	const TArray<FVector2f>& Route = UI->ActiveRoute();
	if (Route.Num() > 1)
	{
		TArray<FVector2f> RPx;
		for (const FVector2f& W : Route)
		{
			RPx.Add(ToScreen(W));
		}
		Lines(Layer + 4, RPx, FLinearColor(0.f, 0.f, 0.f, 0.55f), 9.f);
		Lines(Layer + 5, RPx, UI->ActiveColour(), 5.f);
	}

	TArray<TPair<FVector2f, FString>> Hover;   // what the cursor can name

	// Places: small grey dots (name on hover).
	for (const FMapPoi& P : Data->Pois)
	{
		if (!View.IsInside(P.At) || P.Name.IsEmpty())
		{
			continue;
		}
		const FVector2f At = ToScreen(P.At);
		Dot(Layer + 6, At, 6.f, FLinearColor(0.f, 0.f, 0.f, 0.85f));
		Dot(Layer + 7, At, 4.5f, FLinearColor(0.8f, 0.83f, 0.86f));
		Hover.Add({At, P.Name});
	}

	// Blips: mission and job starts, coppers.
	const bool bBlink = FMath::Fmod(FPlatformTime::Seconds(), 0.5) < 0.25;
	const FSlateFontInfo Bold = FCoreStyle::GetDefaultFontStyle("Bold", 15);
	for (const FMapBlip& B : UI->Blips)
	{
		const FVector2f At = ToScreen(B.At);
		const FLinearColor Col = B.bFlash ? (bBlink ? FLinearColor(0.95f, 0.15f, 0.15f) : FLinearColor(0.25f, 0.45f, 1.f)) : B.Colour;
		Dot(Layer + 8, At, 11.f, FLinearColor(0.f, 0.f, 0.f, 0.85f));
		Dot(Layer + 9, At, 9.f, Col);
		if (!B.Letter.IsEmpty())
		{
			Text(Layer + 10, At + FVector2f(-5.f, -10.f), B.Letter, Bold, FLinearColor(0.05f, 0.05f, 0.05f));
		}
		Hover.Add({At, B.Name});
	}

	// Waypoints: the mission's yellow dot, your purple flag.
	if (const TOptional<FVector2f> M = UI->GetMissionWaypoint())
	{
		const FVector2f At = ToScreen(*M);
		Dot(Layer + 8, At, 10.f, FLinearColor(0.f, 0.f, 0.f, 0.85f));
		Dot(Layer + 9, At, 8.f, FLinearColor(1.f, 0.85f, 0.2f));
		Dot(Layer + 10, At, 3.f, FLinearColor(0.f, 0.f, 0.f, 0.85f));
		Hover.Add({At, TEXT("Mission")});
	}
	if (const TOptional<FVector2f> U = UI->GetUserWaypoint())
	{
		const FVector2f At = ToScreen(*U);
		const FLinearColor Purple(0.7f, 0.35f, 1.f);
		Lines(Layer + 11, {At, At + FVector2f(0.f, -26.f)}, FLinearColor(0.f, 0.f, 0.f, 0.9f), 4.f);
		Lines(Layer + 12, {At, At + FVector2f(0.f, -26.f)}, FLinearColor(0.95f, 0.95f, 0.95f), 2.f);
		Lines(Layer + 12, {At + FVector2f(1.f, -26.f), At + FVector2f(17.f, -20.f), At + FVector2f(1.f, -14.f), At + FVector2f(1.f, -26.f)}, Purple, 6.f);
		Dot(Layer + 11, At, 3.5f, FLinearColor(0.f, 0.f, 0.f, 0.9f));
		Dot(Layer + 12, At, 2.f, Purple);
		Hover.Add({At, TEXT("Waypoint")});
	}

	// You: an arrow pointing where the camera looks.
	FVector2f Me, Fwd;
	if (UMapUI::GetViewer(GetWorld(), Me, Fwd))
	{
		const FVector2f At = ToScreen(Me);
		const FVector2f Side(-Fwd.Y, Fwd.X);
		const TArray<FVector2f> Arrow{At + Fwd * 14.f, At - Fwd * 8.f + Side * 10.f, At - Fwd * 4.f, At - Fwd * 8.f - Side * 10.f, At + Fwd * 14.f};
		Lines(Layer + 13, Arrow, FLinearColor(0.f, 0.f, 0.f, 0.9f), 7.f);
		Lines(Layer + 14, Arrow, FLinearColor::White, 3.f);
		Hover.Add({At, TEXT("You")});
	}

	// Top bar and button prompts.
	const FLinearColor Bar(0.f, 0.f, 0.f, 0.72f);
	Fill(Layer + 15, FVector2f::ZeroVector, FVector2f(Size.X, 64.f), Bar);
	Text(Layer + 16, FVector2f(36.f, 12.f), TEXT("PORTSMOUTH"), FCoreStyle::GetDefaultFontStyle("Bold", 30), FLinearColor::White);
	const FString Prompts[][2] = {{TEXT("Enter"), UI->GetUserWaypoint() ? TEXT("Remove waypoint") : TEXT("Waypoint")},
		{TEXT("Scroll"), TEXT("Zoom")}, {TEXT("Drag"), TEXT("Move")}, {TEXT("M"), TEXT("Back")}};
	const FSlateFontInfo Small = FCoreStyle::GetDefaultFontStyle("Bold", 13);
	float X = Size.X - 36.f;
	for (int32 i = UE_ARRAY_COUNT(Prompts) - 1; i >= 0; --i)
	{
		const float LW = Width(Prompts[i][1], Regular);
		const float KW = Width(Prompts[i][0], Small) + 14.f;
		X -= LW;
		Text(Layer + 16, FVector2f(X, Size.Y - 48.f), Prompts[i][1], Regular, FLinearColor(0.95f, 0.95f, 0.95f));
		X -= KW + 8.f;
		Fill(Layer + 16, FVector2f(X, Size.Y - 50.f), FVector2f(KW, 26.f), FLinearColor(0.95f, 0.95f, 0.95f));
		Text(Layer + 17, FVector2f(X + 7.f, Size.Y - 46.f), Prompts[i][0], Small, FLinearColor(0.05f, 0.05f, 0.05f));
		X -= 26.f;
	}

	// The name of whatever's under the cursor.
	float Best = 18.f;
	const FString* Name = nullptr;
	for (const TPair<FVector2f, FString>& H : Hover)
	{
		const float D = FVector2f::Distance(H.Key, Cursor);
		if (D < Best && !H.Value.IsEmpty())
		{
			Best = D;
			Name = &H.Value;
		}
	}
	if (Name)
	{
		const float W = Width(*Name, Regular) + 20.f;
		const FVector2f At = Cursor + FVector2f(20.f, -34.f);
		Fill(Layer + 18, At, FVector2f(W, 30.f), FLinearColor(0.f, 0.f, 0.f, 0.8f));
		Fill(Layer + 19, At, FVector2f(4.f, 30.f), FLinearColor(1.f, 1.f, 1.f, 0.9f));
		Text(Layer + 19, At + FVector2f(12.f, 3.f), *Name, Regular, FLinearColor::White);
	}
	return Layer + 20;
}
