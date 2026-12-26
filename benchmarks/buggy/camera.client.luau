--!strict
local run = game:GetService("RunService")
run:BindToRenderStep("Offset", Enum.RenderPriority.Camera.Value + 1, function()
    local camera = workspace.CurrentCamera
    if camera then camera.CFrame *= CFrame.new(0, 1, 0) end
end)
