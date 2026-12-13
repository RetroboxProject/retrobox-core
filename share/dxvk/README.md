# Forced DXVK builds

A build put here is used by Windows games instead of the DXVK of Proton, for
GPUs whose Vulkan is older than what modern DXVK needs. The layout is that of
batocera's `system/wine/dxvk`, one folder per build:

```
share/dxvk/
└── 1.10.3/
    ├── vulkan        optional: the Vulkan version the build needs, such as 1.1
    ├── x32/*.dll     32-bit DLLs
    └── x64/*.dll     64-bit DLLs
```

`x32/` and `x64/` directly in `share/dxvk` work too, as a single build.

- Both `x32` and `x64` need `d3d9.dll`, `d3d10core.dll`, `d3d11.dll` and
  `dxgi.dll`, else the folder is ignored. Without `d3d8.dll`, Direct3D 8 runs
  on WineD3D.
- The newest build (by folder name) that the GPU can run is used, even where
  Proton's own DXVK would work.
- Without a `vulkan` file, a name starting at version 2 means Vulkan 1.3, and
  anything else (1.x, DXVK-Sarek) means 1.1.
- Other DLLs found (`d3d12`, `d3d12core`, `nvapi`, `nvapi64`, `ddraw`) replace
  Proton's in the same way.

The *DXVK* option set to off skips all this.
