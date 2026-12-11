#include "PoliceSpawner.h"
#include "../Player/HeatComponent.h"
#include "Misc/AutomationTest.h"

#if WITH_DEV_AUTOMATION_TESTS

// Run: UnrealEditor-Cmd StrangeTime.uproject -nullrhi -unattended -ExecCmds="Automation RunTests StrangeTime.Police; Quit"
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FPoliceHeatTest, "StrangeTime.Police.Heat", EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)
bool FPoliceHeatTest::RunTest(const FString& Parameters)
{
	UHeatComponent* H = NewObject<UHeatComponent>(GetTransientPackage());
	H->ReportCrime(5, true);
	TestEqual(TEXT("wanted"), H->Heat, UHeatComponent::MaxHeat);

	// An officer keeps seeing you: you stay hot, however long it goes on.
	for (int32 i = 0; i < 600; ++i)
	{
		UPoliceSpawner::ApplySight(H, true);
		H->Step(1.f);
	}
	TestEqual(TEXT("seen: stays hot"), H->Heat, UHeatComponent::MaxHeat);

	// Out of sight for LoseTime: one level, then the clock starts again.
	UPoliceSpawner::ApplySight(H, false);
	H->Step(H->LoseTime - 1.f);
	TestEqual(TEXT("not yet"), H->Heat, UHeatComponent::MaxHeat);
	H->Step(2.f);
	TestEqual(TEXT("unseen for LoseTime: drops"), H->Heat, UHeatComponent::MaxHeat - 1);
	H->Step(H->LoseTime - 1.f);
	TestEqual(TEXT("the clock restarted"), H->Heat, UHeatComponent::MaxHeat - 1);
	return true;
}

#endif
