using UnrealBuildTool;

public class StrangeTime : ModuleRules
{
	public StrangeTime(ReadOnlyTargetRules Target) : base(Target)
	{
		PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
		PublicDependencyModuleNames.AddRange(new string[] { "Core", "CoreUObject", "Engine", "InputCore", "AIModule",
			"Slate", "SlateCore", "UMG", "ChaosVehicles" });
		PrivateDependencyModuleNames.AddRange(new string[] { "RHI", "RenderCore", "Json", "MeshDescription",
			"StaticMeshDescription", "AssetRegistry",
			"MassCore", "MassEntity", "MassCommon", "MassActors", "MassSpawner", "MassSimulation", "MassLOD", "MassMovement",
			"MassRepresentation" });

		if (Target.Platform == UnrealTargetPlatform.Win64)
		{
			PublicSystemLibraries.Add("dxgi.lib");   // BenchSubsystem: video memory use
		}
	}
}
