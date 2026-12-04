[![License: LGPL v3](https://img.shields.io/badge/License-LGPL%20v3-blue.svg)](https://www.gnu.org/licenses/lgpl-3.0)

# RFEM6_Toolkit

This toolkit connects the [Buildings and Habitats object Model (BHoM)](https://bhom.xyz) to [RFEM 6](https://www.dlubal.com/en/products/rfem-fea-software/rfem/what-is-rfem) using **Dlubal API II (gRPC)** via the [`Dlubal.Api.NetFramework`](https://www.nuget.org/packages/Dlubal.Api.NetFramework) package.

### Supported versions

**RFEM 6.15.x** is the only supported and tested version. Earlier versions used the RFEM Web Service API, which Dlubal no longer maintains; see [Dlubal’s API transition notice](https://github.com/dlubal-software/Dlubal_CSharp_Client#important-notice-webservice-maintenance-and-dlubal-api-transition).

> [!WARNING]
> The `Debug_V682` / `Release_V682` (RFEM 6.08.2) and `Debug_V12` / `Release_V12` (RFEM 6.12.11) build configurations are kept in the solution for reference only. These versions no longer work due to changes in the RFEM API and are therefore not supported.

For RFEM5 refer to: https://github.com/BHoM/RFEM5_Toolkit

### Documentation

See the [RFEM6_Toolkit Wiki](https://github.com/BHoM/RFEM6_Toolkit/wiki) for setup, usage, and the [supported features and current limitations](https://github.com/BHoM/RFEM6_Toolkit/wiki/Feature-Overview).

---

## Requirements

- **RFEM 6.15.x** running locally (adapter connects to the active instance or opens/creates a model).
- **API key** in `%LocalAppData%\Dlubal\api\config.ini`. Creating the adapter writes a template file there if missing; paste your key into the `default` entry (from Extranet > API & Cloud). Leave the constructor `apiKeyName` empty to use that default.
- **BHoM** assemblies under `C:\ProgramData\BHoM\Assemblies` (standard BHoM install).
- Client dependencies copied to `C:\ProgramData\BHoM\Assemblies\RFEM6_Client\` on build (see [Post-build deployment](#post-build-deployment) below).
- Development target: **.NET Framework 4.8**.

---

## Post-build deployment

The oM, Engine, and Adapter projects define **PostBuild** targets that run after each successful build:

1. Copies `RFEM6_oM.dll`, `RFEM6_Engine.dll`, and `RFEM6_Adapter.dll` to `C:\ProgramData\BHoM\Assemblies\`
2. Copies dependent DLLs from the adapter build output to `C:\ProgramData\BHoM\Assemblies\RFEM6_Client\`

This lets a local BHoM install (Rhino/Grasshopper, Excel, etc.) load the toolkit and gRPC client without manual copying.

**Local builds:** If you do not want files copied to `ProgramData` (permissions, multiple toolkits, or side-by-side versions), build with:

```text
dotnet build RFEM6_Adapter\RFEM6_Adapter.csproj -p:RunPostBuildEvent=Never
```

and copy `Build\net48\` outputs yourself.

**CI:** Build agents often have no RFEM install and may block writes to `ProgramData`. Pipelines should use `RunPostBuildEvent=Never` (or remove/condition the target) and publish artefacts from `Build\net48\` instead.

**Tests:** Most tests under `.ci/unit-tests` push to the running RFEM6 instance and call `Wipeout()` in their teardown, which deletes every object in the active model. Only run them against an empty test model.

---

## Developers

See [Coding with BHoM](https://bhom.xyz/documentation/Guides-and-Tutorials/Coding-with-BHoM/).

Build the solution (adapter, engine, oM). Ensure BHoM DLLs are installed under `ProgramData` as for a normal BHoM deployment.

---

## Contributing

See the BHoM [contributing guidelines](https://github.com/BHoM/BHoM/blob/main/CONTRIBUTING.md).

---

## Licence

BHoM is free software licensed under the [GNU LGPL v3](https://www.gnu.org/licenses/lgpl-3.0.html).  
Each contributor holds copyright over their respective contributions.  
See [LICENSE](https://github.com/BHoM/BHoM/blob/main/LICENSE) and [COPYRIGHT_HEADER](https://github.com/BHoM/BHoM/blob/main/COPYRIGHT_HEADER.txt).
