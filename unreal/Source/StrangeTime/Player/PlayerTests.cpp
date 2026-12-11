#include "HeatComponent.h"
#include "MeleeComponent.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

// Run: UnrealEditor-Cmd StrangeTime.uproject -nullrhi -unattended -ExecCmds="Automation RunTests StrangeTime.Player; Quit"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPlayerHeatTest, "StrangeTime.Player.Heat", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FPlayerHeatTest::RunTest(const FString& Parameters)
{
	// With no police about, a punch-up and a bit more is needed (3 suspicion) before someone calls them.
	UHeatComponent* H = NewObject<UHeatComponent>(GetTransientPackage());
	H->ReportCrime(1, false);
	H->ReportCrime(1, false);
	TestEqual(TEXT("two slips: still nothing"), H->Heat, 0);
	H->ReportCrime(1, false);
	TestEqual(TEXT("a spree: called in"), H->Heat, 1);
	H->ReportCrime(1, false);
	TestEqual(TEXT("unwitnessed once they're after you: nothing"), H->Heat, 1);
	H->ReportCrime(5, true);
	TestEqual(TEXT("witnessed: capped at 3"), H->Heat, UHeatComponent::MaxHeat);

	// Out of sight for LoseTime drops a level; in sight it doesn't.
	H->bCopSeesPlayer = true;
	H->Step(100.f);
	TestEqual(TEXT("seen: no cooling"), H->Heat, 3);
	H->bCopSeesPlayer = false;
	H->Step(H->LoseTime + 0.1f);
	TestEqual(TEXT("unseen: one level"), H->Heat, 2);

	// Suspicion fades, so slips spread out don't add up.
	UHeatComponent* S = NewObject<UHeatComponent>(GetTransientPackage());
	S->ReportCrime(2, false);
	S->Step(60.f);
	S->ReportCrime(2, false);
	TestEqual(TEXT("faded suspicion: no call"), S->Heat, 0);

	// Straight to a star, witnesses or not; then only if seen.
	UHeatComponent* B = NewObject<UHeatComponent>(GetTransientPackage());
	B->ReportBlatant(false);
	TestEqual(TEXT("blatant: one star"), B->Heat, 1);
	B->ReportBlatant(false);
	TestEqual(TEXT("blatant, unseen again: same"), B->Heat, 1);
	B->ReportBlatant(true);
	TestEqual(TEXT("blatant, seen: two"), B->Heat, 2);
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPlayerMeleeTest, "StrangeTime.Player.Melee", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FPlayerMeleeTest::RunTest(const FString& Parameters)
{
	UMeleeComponent* M = NewObject<UMeleeComponent>(GetTransientPackage());
	M->InitializeComponent();
	TestEqual(TEXT("starts healthy"), M->Health, 100.f);
	M->TakeHit(30.f, FVector::ForwardVector);
	TestEqual(TEXT("a hit"), M->Health, 70.f);
	M->TakeHit(500.f, FVector::ForwardVector);
	TestEqual(TEXT("knocked out: refilled"), M->Health, 100.f);
	M->MinHealth = 50.f;
	M->TakeHit(80.f, FVector::ForwardVector);
	TestEqual(TEXT("scripted fight: never below MinHealth"), M->Health, 50.f);
	return true;
}

#endif
