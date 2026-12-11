#include "MapUI.h"

#include "Minimap.h"

#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "UnrealClient.h"

#include "Blueprint/UserWidget.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"

static TAutoConsoleVariable<int32> CVarMinimap(TEXT("st.Minimap"), 0,
	TEXT("1: show the minimap, bottom left, without the game's HUD."));

bool UMapUI::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UMapUI::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UMapUI, STATGROUP_Tickables);
}

void UMapUI::Tick(float)
{
	const bool bWant = CVarMinimap.GetValueOnGameThread() != 0;
	if (bWant && !Minimap)
	{
		if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
		{
			Minimap = CreateWidget<UMinimap>(PC);
			Minimap->SetDesiredSizeInViewport(FVector2D(240, 240));
			Minimap->AddToViewport();
		}
	}
	else if (!bWant && Minimap)
	{
		Minimap->RemoveFromParent();
		Minimap = nullptr;
	}
	if (Minimap && GEngine && GEngine->GameViewport)
	{
		// Bottom left, 24 px in. (Anchors set before AddToViewport are ignored, so place it by hand.)
		const FVector2D View = GEngine->GameViewport->Viewport ? FVector2D(GEngine->GameViewport->Viewport->GetSizeXY()) : FVector2D::ZeroVector;
		Minimap->SetPositionInViewport(FVector2D(24.0, View.Y - 24.0 - 240.0), false);
	}
}
