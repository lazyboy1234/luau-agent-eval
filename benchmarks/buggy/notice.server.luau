--!strict
local welcome = game:GetService("ReplicatedStorage"):WaitForChild("Welcome") :: RemoteFunction
local connection = game:GetService("Players").PlayerAdded:Connect(function(player)
    welcome:InvokeClient(player, "Welcome!")
end)
game:BindToClose(function() connection:Disconnect() end)
