#include "Weather.h"

#include "Camera/PlayerCameraManager.h"
#include "Components/MeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstance.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/ConstructorHelpers.h"

static TAutoConsoleVariable<float> CVarWetness(TEXT("st.Wetness"), -1.f,
	TEXT("The street's wetness, 0 dry to 1 soaked, over the level's Weather actor. -1: the level's own."));
static TAutoConsoleVariable<float> CVarRain(TEXT("st.Rain"), -1.f,
	TEXT("How hard it rains, 0 to 1, over the level's Weather actor. -1: the level's own."));

AWeather::AWeather()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent->SetMobility(EComponentMobility::Movable);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	for (const float Radius : {400.f, 900.f})       // cm; the engine's cylinder is 100 across and tall
	{
		UStaticMeshComponent* Sheet = CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("Rain%.0f"), Radius));
		Sheet->SetupAttachment(RootComponent);
		Sheet->SetStaticMesh(Cylinder.Object);
		Sheet->SetRelativeScale3D(FVector(Radius / 50.f, Radius / 50.f, 20.f));
		Sheet->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Sheet->SetCastShadow(false);
		Sheet->SetVisibility(false);
		Sheet->bVisibleInRayTracing = false;
		RainSheets.Add(Sheet);
	}
}

void AWeather::BeginPlay()
{
	Super::BeginPlay();

	TMap<UMaterialInterface*, UMaterialInstanceDynamic*> Swap;
	for (UMaterialInstance* W : Wet)
	{
		UMaterialInterface* Dry = W ? W->Parent.Get() : nullptr;
		if (!Dry)
		{
			continue;
		}
		FBlend& B = Blends.AddDefaulted_GetRef();
		for (const FScalarParameterValue& P : W->ScalarParameterValues)
		{
			float D = P.ParameterValue;
			Dry->GetScalarParameterValue(P.ParameterInfo, D);
			B.Scalars.Emplace(P.ParameterInfo.Name, D, P.ParameterValue);
		}
		for (const FVectorParameterValue& P : W->VectorParameterValues)
		{
			FLinearColor D = P.ParameterValue;
			Dry->GetVectorParameterValue(P.ParameterInfo, D);
			B.Vectors.Emplace(P.ParameterInfo.Name, D, P.ParameterValue);
		}
		UMaterialInstanceDynamic* M = UMaterialInstanceDynamic::Create(Dry, this);
		Live.Add(M);
		Swap.Add(Dry, M);
		Swap.Add(W, M);
	}

	int32 Slots = 0;
	for (TActorIterator<AActor> It(GetWorld()); It; ++It)
	{
		TInlineComponentArray<UMeshComponent*> Meshes(*It);
		for (UMeshComponent* C : Meshes)
		{
			for (int32 i = 0; i < C->GetNumMaterials(); ++i)
			{
				if (UMaterialInstanceDynamic** M = Swap.Find(C->GetMaterial(i)))
				{
					C->SetMaterial(i, *M);
					++Slots;
				}
			}
		}
	}
	UE_LOG(LogTemp, Log, TEXT("Weather: %d surfaces in %d slots"), Live.Num(), Slots);

	if (RainMaterial)
	{
		RainLive = UMaterialInstanceDynamic::Create(RainMaterial, this);
		for (UStaticMeshComponent* Sheet : RainSheets)
		{
			Sheet->SetMaterial(0, RainLive);
		}
	}
}

void AWeather::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const float Over = CVarWetness.GetValueOnGameThread();
	const float W = FMath::Clamp(Over >= 0.f ? Over : Wetness, 0.f, 1.f);
	if (!FMath::IsNearlyEqual(W, Applied, 1e-4f))
	{
		Apply(W);
	}

	const float OverRain = CVarRain.GetValueOnGameThread();
	const float R = RainLive ? FMath::Clamp(OverRain >= 0.f ? OverRain : Rain, 0.f, 1.f) : 0.f;
	if (R != RainApplied)
	{
		RainApplied = R;
		if (RainLive)
		{
			RainLive->SetScalarParameterValue(TEXT("Rain"), R);
		}
		for (UStaticMeshComponent* Sheet : RainSheets)
		{
			Sheet->SetVisibility(R > 0.f);
		}
	}
	if (R > 0.f)
	{
		if (const APlayerCameraManager* Cam = UGameplayStatics::GetPlayerCameraManager(this, 0))
		{
			SetActorLocation(Cam->GetCameraLocation());
		}
	}
}

void AWeather::Apply(float W)
{
	Applied = W;
	for (int32 i = 0; i < Live.Num(); ++i)
	{
		for (const auto& [Name, Dry, Soaked] : Blends[i].Scalars)
		{
			Live[i]->SetScalarParameterValue(Name, FMath::Lerp(Dry, Soaked, W));
		}
		for (const auto& [Name, Dry, Soaked] : Blends[i].Vectors)
		{
			Live[i]->SetVectorParameterValue(Name, FMath::Lerp(Dry, Soaked, W));
		}
	}
}
