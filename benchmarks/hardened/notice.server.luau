--!strict
local welcome = game:GetService("ReplicatedStorage"):WaitForChild("Welcome") :: RemoteEvent
local connection = game:GetService("Players").PlayerAdded:Connect(function(player)
    welcome:FireClient(player, "Welcome!")
end)
game:BindToClose(function() connection:Disconnect() end)
