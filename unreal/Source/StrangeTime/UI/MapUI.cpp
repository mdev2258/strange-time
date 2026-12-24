#include "MapUI.h"

#include "BigMap.h"
#include "Minimap.h"

#include "Blueprint/UserWidget.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "GameFramework/PlayerController.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "UnrealClient.h"

DEFINE_LOG_CATEGORY_STATIC(LogMapUI, Log, All);

static TAutoConsoleVariable<int32> CVarMinimap(TEXT("st.Minimap"), 0,
	TEXT("1: show the minimap, bottom left, without the game's HUD."));
static TAutoConsoleVariable<int32> CVarBigMap(TEXT("st.BigMap"), 0,
	TEXT("1: open the big map (it sets itself back to 0)."));

static FAutoConsoleCommandWithWorldAndArgs CmdWaypoint(TEXT("st.Waypoint"),
	TEXT("st.Waypoint <x> <y> (level cm; snapped to the nearest road) drops your waypoint; st.Waypoint off removes it."),
	FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Args, UWorld* World)
	{
		UMapUI* UI = World ? World->GetSubsystem<UMapUI>() : nullptr;
		if (!UI)
		{
			return;
		}
		if (Args.Num() >= 2)
		{
			UI->SetUserWaypoint(FVector2f(FCString::Atof(*Args[0]), FCString::Atof(*Args[1])));
		}
		else
		{
			UI->SetUserWaypoint({});
		}
	}));

bool UMapUI::DoesSupportWorldType(const EWorldType::Type WorldType) const
{
	return WorldType == EWorldType::Game || WorldType == EWorldType::PIE;
}

TStatId UMapUI::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UMapUI, STATGROUP_Tickables);
}

TSharedPtr<const FMapData> UMapUI::GetData() const
{
	return FMapData::Get(FMapData::AreaForMap(GetWorld()->GetMapName()));
}

bool UMapUI::GetViewer(const UWorld* World, FVector2f& Pos, FVector2f& Fwd)
{
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	if (!PC || !PC->PlayerCameraManager)
	{
		return false;
	}
	const AActor* Body = PC->GetPawnOrSpectator();
	const FVector P = Body ? Body->GetActorLocation() : PC->PlayerCameraManager->GetCameraLocation();
	const float Yaw = FMath::DegreesToRadians(PC->PlayerCameraManager->GetCameraRotation().Yaw);
	Pos = FVector2f(P.X, P.Y);
	Fwd = FVector2f(FMath::Cos(Yaw), FMath::Sin(Yaw));
	return true;
}

FLinearColor UMapUI::ActiveColour() const
{
	return UserWaypoint ? FLinearColor(0.7f, 0.35f, 1.f) : FLinearColor(1.f, 0.85f, 0.2f);
}

void UMapUI::SetMissionWaypoint(TOptional<FVector2f> At)
{
	MissionWaypoint = At;
	NextRefresh = 0.0;
	if (!At)
	{
		MissionRoute.Reset();
	}
}

void UMapUI::SetUserWaypoint(TOptional<FVector2f> At)
{
	if (At)
	{
		if (TSharedPtr<const FMapData> D = GetData())
		{
			At = D->NearestOnRoad(*At);
		}
	}
	UserWaypoint = At;
	NextRefresh = 0.0;
	if (!At)
	{
		UserRoute.Reset();
	}
}

void UMapUI::RefreshRoutes()
{
	FVector2f Me, Fwd;
	TSharedPtr<const FMapData> D = GetData();
	if (!D.IsValid() || !GetViewer(GetWorld(), Me, Fwd))
	{
		return;
	}
	const bool bOneWays = Radar.IsValid() && Radar->bDriving;
	auto Refresh = [&](const TOptional<FVector2f>& To, TArray<FVector2f>& Route)
	{
		Route = To ? D->Route(Me, *To, bOneWays) : TArray<FVector2f>();
	};
	Refresh(MissionWaypoint, MissionRoute);
	Refresh(UserWaypoint, UserRoute);
	if (UserWaypoint)
	{
		float Len = 0.f;
		for (int32 i = 0; i + 1 < UserRoute.Num(); ++i)
		{
			Len += FVector2f::Distance(UserRoute[i], UserRoute[i + 1]);
		}
		UE_LOG(LogMapUI, Log, TEXT("GPS: %d points, %.0f m (%.0f m as the crow flies)"), UserRoute.Num(), Len / 100.f,
			FVector2f::Distance(Me, *UserWaypoint) / 100.f);
	}
}

void UMapUI::ToggleBigMap()
{
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (BigMap)
	{
		BigMap->RemoveFromParent();
		BigMap = nullptr;
		UGameplayStatics::SetGamePaused(GetWorld(), false);
		if (PC)
		{
			PC->SetInputMode(FInputModeGameOnly());
			PC->SetShowMouseCursor(false);
		}
	}
	else if (PC)
	{
		BigMap = CreateWidget<UBigMap>(PC);
		BigMap->AddToViewport(100);
		BigMap->Open();
		UGameplayStatics::SetGamePaused(GetWorld(), true);
		FInputModeUIOnly Mode;
		Mode.SetWidgetToFocus(BigMap->TakeWidget());
		PC->SetInputMode(Mode);
		PC->SetShowMouseCursor(true);
	}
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

	if (CVarBigMap.GetValueOnGameThread() != 0)
	{
		CVarBigMap->Set(0, ECVF_SetByConsole);   // a plain Set loses to the console: it reopened for ever
		if (!BigMap)
		{
			ToggleBigMap();
		}
	}

	// Keep the sat nav's routes up to date as you move; reaching your own waypoint clears it.
	const double Now = FPlatformTime::Seconds();
	if (Now >= NextRefresh && (MissionWaypoint || UserWaypoint))
	{
		NextRefresh = Now + 1.0;
		FVector2f Me, Fwd;
		if (UserWaypoint && GetViewer(GetWorld(), Me, Fwd) && FVector2f::Distance(Me, *UserWaypoint) < 1500.f)
		{
			SetUserWaypoint({});
		}
		RefreshRoutes();
	}
}
