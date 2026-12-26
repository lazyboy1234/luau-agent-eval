--!strict
local run = game:GetService("RunService")
local key = "CameraOffset"
run:BindToRenderStep(key, Enum.RenderPriority.Camera.Value + 1, function()
    local camera = workspace.CurrentCamera
    if camera then camera.CFrame *= CFrame.new(0, 1, 0) end
end)
local active = true
local function stop()
    if not active then return end
    active = false
    run:UnbindFromRenderStep(key)
end
script.Destroying:Once(stop)
task.delay(1, stop)
