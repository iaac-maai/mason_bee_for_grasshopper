# Mason Bee for Grasshopper

Computational Design Hackathon (IAAC): team Akshat & Sindhuja

| | |
|---|---|
| **Team** | Akshat Dayal, Sindhuja Davuluri |
| **Tool** | **Mason Bee**: live area check against the brief (Mason Bee Area) and escape distance check (Mason Bee Fire Escape). See [`tool/`](tool/README.md) |
| **Platform** | Rhino / Grasshopper |
| **Tool repository** | https://github.com/iaac-maai/mason_bee_for_grasshopper |
| **Presentation** | _link_ |
| **Video** | _link_ |
| **Final session** | Wednesday 9 December 2026 |

## Objectives and goals

Keep two office checks live while designing, instead of redoing them by hand before each deadline:

- **Mason Bee Area:** do the rooms match the client's brief (areas and counts)?
- **Mason Bee Fire Escape:** can everyone reach an exit within the travel distance limit?

## System architecture

See [How it works](tool/README.md#how-it-works-system-architecture).

## How to use

Rhino 7 or 8, no plugins. See [Set up the Grasshopper definition](tool/README.md#set-up-the-grasshopper-definition).

## Limits

See [Limits](tool/README.md#limits).

## Deliverables

- [ ] Team and tool registered in the class spreadsheet
- [ ] Presentation (objectives and goals, system architecture, limits, video)
- [ ] GitHub repository of the tool
- [ ] Documentation of the tool
- [ ] Video of the tool in use

## AI usage disclosure

| | |
|---|---|
| **Tools** | |
| **Why** | |
| **Where** | |
| **How** | |

**Lessons learned:**

## Repository layout

- [`rhino and gh/`](rhino%20and%20gh/) contains the Rhino test models, Grasshopper definitions and drawing templates.
- [`tool/mason_bee_v2/`](tool/mason_bee_v2/) contains the v2 GhPython scripts, Hops server, Trace scripts, brief and setup guide.
- `tool/grasshopper/`, `tool/rhino/` and `tool/Hops Component/` retain the earlier scripts and documentation.

Open `rhino and gh/mason_bee_v2.gh` with `rhino and gh/mason_bee_test_model.3dm` for the hybrid version. See the [v2 guide](tool/mason_bee_v2/README.md) for server startup and current Trace limitations. Earlier definitions retain their embedded scripts and may need explicit brief and Move Wall paths after relocation.
