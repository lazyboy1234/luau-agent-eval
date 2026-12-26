--!strict
return function(store: DataStore, key: string)
    task.wait()
    return pcall(function()
        store:UpdateAsync(key, function(old)
            return (old or 0) + 1
        end)
    end)
end
