using UnrealBuildTool;

public class StrangeTimeTarget : TargetRules
{
	public StrangeTimeTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Game;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("StrangeTime");
	}
}
