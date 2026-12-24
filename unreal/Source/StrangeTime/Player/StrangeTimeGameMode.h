#pragma once

#include "CoreMinimal.h"
#include "GameFramework/GameModeBase.h"
#include "StrangeTimeGameMode.generated.h"

class ACharacter;
class USwitchManager;
class UCharacterProfile;
class AStrangeCar;
class UHeatComponent;
class UMeleeComponent;
class UStoryRunner;

/**
 * The game: you're Neil. The pawn is the Game Animation Sample's motion-matched character
 * (SandboxCharacter_CMC, which brings its own input), wearing Neil's MetaHuman; the camera is
 * AThirdPersonCamera. He starts at the PlayerStart tagged "Neil_Start", or any PlayerStart, with
 * Kane (the same character in his MetaHuman) beside him, and Tab switches (USwitchManager).
 * URL options: ?mode=buddy|sky|merged|solo (how Tab works, default sky), ?companion=0 (no Kane),
 * ?heat=<n> (that many stars, at ?heatat=<s>, default 3), ?punch=<s> (punch once a second from then on), ?hud=0 (no HUD), ?enterat=<s> / ?leaveat=<s> (test hooks: press E for the player at that time), ?switchat=<seconds> (a test hook: press Tab for the player that long after he spawns, or with
 * ?blackout=1 black him out instead). -Story=m3 on the command line (with -BenchSeconds) plays the M3 run, see UStoryRunner.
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

	/** Who the other one looks like (BP_Kane). */
	UPROPERTY(EditDefaultsOnly, Category = "Strange Time")
	TSoftClassPtr<AActor> CompanionLook;

	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Strange Time")
	TObjectPtr<USwitchManager> Switcher;

	/** Their numbers (DA_Neil, DA_Kane from Python/make_profiles.py): speed, jump, punch, driving. */
	UPROPERTY(EditDefaultsOnly, Category = "Strange Time")
	TSoftObjectPtr<UCharacterProfile> NeilProfile;
	UPROPERTY(EditDefaultsOnly, Category = "Strange Time")
	TSoftObjectPtr<UCharacterProfile> KaneProfile;

	/** ?hud=0 leaves the HUD out (to bench what it costs). */
	bool bHud = true;

	/** The wanted level: one, for the body (it follows whoever you are). */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category = "Strange Time")
	TObjectPtr<UHeatComponent> Heat;

	/** Left mouse: a punch. Anyone it lands on is a crime (once each). */
	void Punch(APlayerController* PC);

	/** Whose numbers this body runs on: Kane's if it's his, else Neil's. */
	UCharacterProfile* ProfileOf(const APawn* Who) const;

	/** E or F: get in the nearest car (a live one, else nick a parked one), or out of the one you're in. */
	void Interact(APlayerController* PC);

	/** Who the player controls to be that character: the car he's sitting in, else himself. */
	APawn* BodyOf(APawn* Who) const;
	bool IsSeated(const APawn* Who) const;

	/**
	 * Dresses a Game Animation Sample character as a MetaHuman: spawns LookClass on the
	 * character's mesh, hides that mesh (still animating) and retargets the MetaHuman's body
	 * onto it. Returns the MetaHuman, or null if it couldn't be spawned.
	 */
	static AActor* Dress(ACharacter* Who, UClass* LookClass);

protected:
	virtual void InitGame(const FString& MapName, const FString& Options, FString& ErrorMessage) override;
	virtual void StartPlay() override;
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
	virtual APawn* SpawnDefaultPawnAtTransform_Implementation(AController* NewPlayer, const FTransform& SpawnTransform) override;
	virtual void FinishRestartPlayer(AController* NewPlayer, const FRotator& StartRotation) override;

private:
	void PunchLanded(AActor* Victim);
	void Arrested(AActor* Target);   // the police have him: black out, wake up at the start
	void Enter(APlayerController* PC, ACharacter* Who, AStrangeCar* Car);
	void Leave(APlayerController* PC, AStrangeCar* Car);
	void ApplyProfile(ACharacter* Who, UCharacterProfile* Profile) const;

	UPROPERTY(Transient)
	TObjectPtr<UCharacterProfile> NeilData;
	UPROPERTY(Transient)
	TObjectPtr<UCharacterProfile> KaneData;
	UPROPERTY(Transient)
	TArray<TObjectPtr<UObject>> CarShaders;   // the never-shown cars whose shaders StartPlay asked for
	TMap<TWeakObjectPtr<APawn>, TWeakObjectPtr<AStrangeCar>> Seats;   // who is driving what
	TSet<TWeakObjectPtr<AActor>> Assaulted;                          // one assault each, however many punches
	bool bBusted = false;
	int32 HeatAt = -1, HeatDelay = 3, PunchFrom = -1;               // test hooks: ?heat=<stars>?heatat=<s>, ?punch=<s>
	float EnterAt = -1.f, LeaveAt = -1.f, SwitchAgainAt = -1.f;      // test hooks
	bool bCompanion = true;
	float SwitchAt = -1.f;
	bool bBlackoutTest = false;
	TWeakObjectPtr<APawn> Companion;
	UPROPERTY(Transient)
	TObjectPtr<UStoryRunner> Story;   // -Story=m3: the scripted gate run
};
