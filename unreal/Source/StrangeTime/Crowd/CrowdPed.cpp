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
		static const FLinearColor Palette[] = {
			{0.03f, 0.05f, 0.14f, 1.f},    // navy
			{0.05f, 0.05f, 0.06f, 1.f},    // black
			{0.12f, 0.12f, 0.13f, 1.f},    // charcoal
			{0.30f, 0.30f, 0.32f, 1.f},    // grey
			{0.45f, 0.03f, 0.03f, 1.f},    // red
			{0.35f, 0.25f, 0.04f, 1.f},    // mustard
			{0.04f, 0.18f, 0.08f, 1.f},    // green
			{0.55f, 0.52f, 0.45f, 1.f},    // stone
			{0.07f, 0.12f, 0.28f, 1.f},    // denim
			{0.14f, 0.07f, 0.04f, 1.f},    // brown
		};
		UMaterialInstanceDynamic* Mid = UMaterialInstanceDynamic::Create(Cloth, this);
		Mid->SetVectorParameterValue(TEXT("Tint"), Palette[FMath::RandRange(0, UE_ARRAY_COUNT(Palette) - 1)]);
		for (int32 i = 0; i < Mesh->GetNumMaterials(); ++i)
		{
			Mesh->SetMaterial(i, Mid);
		}
		Mesh->SetRelativeScale3D(FVector(FMath::FRandRange(0.93f, 1.05f)));
	}
}
