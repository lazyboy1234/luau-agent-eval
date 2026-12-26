--!strict
local run = game:GetService("RunService")
run:BindToRenderStep("Hud", 200, function() print(time()) end)
