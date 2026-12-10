#include "Weather.h"

#include "Components/MeshComponent.h"
#include "EngineUtils.h"
#include "HAL/IConsoleManager.h"
#include "Materials/MaterialInstance.h"
#include "Materials/MaterialInstanceDynamic.h"

static TAutoConsoleVariable<float> CVarWetness(TEXT("st.Wetness"), -1.f,
	TEXT("The street's wetness, 0 dry to 1 soaked, over the level's Weather actor. -1: the level's own."));

AWeather::AWeather()
{
	PrimaryActorTick.bCanEverTick = true;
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
