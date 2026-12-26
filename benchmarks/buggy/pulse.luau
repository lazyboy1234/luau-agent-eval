--!strict
return function(object: Instance)
    spawn(function()
        while true do
            object:SetAttribute("Pulse", (object:GetAttribute("Pulse") or 0) + 1)
        end
    end)
end
