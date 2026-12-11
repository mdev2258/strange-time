#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "StrangeTimeGameMode.generated.h"

class ACharacter;

/**
 * The game: you're Neil. The pawn is the Game Animation Sample's motion-matched character
 * (SandboxCharacter_CMC, which brings its own input), wearing Neil's MetaHuman; the camera is
 * AThirdPersonCamera. He starts at the PlayerStart tagged "Neil_Start", or any PlayerStart.
 *
 * Not the project's default game mode (the bench wants the spectator): play it with
 * ?game=/Script/StrangeTime.StrangeTimeGameMode on the map, as Scripts/play.ps1 does.
 */
UCLASS()
class STRANGETIME_API AStrangeTimeGameMode : public AGameModeBase
{
	GENERATED_BODY()

public:
	AStrangeTimeGameMode();

	/** The player's character: the Game Animation Sample's, motion matched, with its own input. */
	UPROPERTY(EditDefaultsOnly, Category = "Strange Time")
	TSoftClassPtr<APawn> Character;

	/** Who the player looks like: a MetaHuman actor made by Python/make_neil.py. */
	UPROPERTY(EditDefaultsOnly, Category = "Strange Time")
	TSoftClassPtr<AActor> Look;

	/**
	 * Dresses a Game Animation Sample character as a MetaHuman: spawns LookClass on the
	 * character's mesh, hides that mesh (still animating) and retargets the MetaHuman's body
	 * onto it. Returns the MetaHuman, or null if it couldn't be spawned.
	 */
	static AActor* Dress(ACharacter* Who, UClass* LookClass);

protected:
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
	virtual APawn* SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform) override;
	virtual void FinishRestartPlayer(AController* NewPlayer, const FRotator& StartRotation) override;
};
