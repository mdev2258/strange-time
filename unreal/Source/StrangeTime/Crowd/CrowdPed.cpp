#include "CrowdPed.h"

#include "Animation/AnimSequence.h"
#include "Components/SkeletalMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

ACrowdPed::ACrowdPed()
{
	PrimaryActorTick.bCanEverTick = false;
	Mesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Mesh"));
	RootComponent = Mesh;
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->SetGenerateOverlapEvents(false);
	Mesh->SetCastShadow(true);
	Mesh->bAffectDistanceFieldLighting = false;   // as the far bodies (UCrowdFarBodies)
	Mesh->bAffectDynamicIndirectLighting = false;
	Mesh->bEnableUpdateRateOptimizations = true;
	Mesh->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::OnlyTickPoseWhenRendered;
	// The mannequin looks down +Y; an actor faces +X.
	Mesh->SetRelativeRotation(FRotator(0.0, -90.0, 0.0));

	static ConstructorHelpers::FObjectFinder<USkeletalMesh> Body(TEXT("/Game/Characters/UEFN_Mannequin/Meshes/SKM_UEFN_Mannequin"));
	if (Body.Succeeded())
	{
		Mesh->SetSkeletalMeshAsset(Body.Object);
	}
}

void ACrowdPed::BeginPlay()
{
	Super::BeginPlay();
	if (UAnimSequence* Walk = LoadObject<UAnimSequence>(nullptr, TEXT("/Game/Characters/UEFN_Mannequin/Animations/Walk/M_Neutral_Walk_Loop_F")))
	{
		Mesh->SetAnimationMode(EAnimationMode::AnimationSingleNode);
		Mesh->PlayAnimation(Walk, true);
		// Out of step with the next one along.
		Mesh->SetPosition(FMath::FRand() * Walk->GetPlayLength());
		Mesh->SetPlayRate(0.9f + 0.2f * FMath::FRand());
	}
	// Their own clothes and height: one dynamic material instance each, made once (nothing ticks).
	// M_CrowdPed comes from Python/make_crowd_material.py; without it they stay the mannequin's orange.
	if (UMaterialInterface* Cloth = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/M_CrowdPed")))
	{
		// Muted, as a wet Portsmouth street is: nothing that stands out more than the shop signs. Repeats weight the pick.
		static const FLinearColor Navy(0.022f, 0.032f, 0.08f), Black(0.018f, 0.018f, 0.022f), Charcoal(0.06f, 0.06f, 0.068f),
			Olive(0.07f, 0.08f, 0.035f), Stone(0.25f, 0.22f, 0.17f), Grey(0.14f, 0.14f, 0.15f), Denim(0.05f, 0.09f, 0.18f),
			Brown(0.08f, 0.045f, 0.025f), DullRed(0.16f, 0.025f, 0.02f), Mustard(0.26f, 0.16f, 0.025f), White(0.3f, 0.29f, 0.27f);
		static const FLinearColor Tops[] = {Navy, Navy, Navy, Black, Black, Black, Charcoal, Charcoal, Charcoal,
			Olive, Olive, Stone, Stone, DullRed, Mustard};
		static const FLinearColor Trousers[] = {Navy, Black, Black, Grey, Denim, Denim, Brown};
		static const FLinearColor Skins[] = {{0.55f, 0.33f, 0.23f}, {0.48f, 0.27f, 0.17f}, {0.4f, 0.22f, 0.13f},
			{0.27f, 0.14f, 0.075f}, {0.15f, 0.075f, 0.04f}, {0.075f, 0.038f, 0.022f}};
		static const FLinearColor Hairs[] = {Black, Black, Brown, Brown, {0.03f, 0.016f, 0.008f}, {0.3f, 0.2f, 0.08f},
			Grey, Navy, Charcoal};                                             // the last two read as hats
		static const FLinearColor Shoes[] = {Black, Black, Brown, Charcoal, White};
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Cloth, this);
		auto Wear = [Mid](const TCHAR* Part, TArrayView<const FLinearColor> From)
		{
			Mid->SetVectorParameterValue(Part, From[FMath::RandRange(0, From.Num() - 1)]);
		};
		Wear(TEXT("Top"), Tops);
		Wear(TEXT("Trousers"), Trousers);
		Wear(TEXT("Skin"), Skins);
		Wear(TEXT("Hair"), Hairs);
		Wear(TEXT("Shoes"), Shoes);
		for (int32 i = 0; i < Mesh->GetNumMaterials(); ++i)
		{
			Mesh->SetMaterial(i, Mid);
		}
		Mesh->SetRelativeScale3D(FVector(FMath::FRandRange(0.93f, 1.05f)));
	}
}
