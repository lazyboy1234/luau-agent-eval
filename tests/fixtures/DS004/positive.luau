--!strict
return function(store: DataStore, key: string)
    return pcall(function()
        store:UpdateAsync(key, function(old)
            task.wait()
            return (old or 0) + 1
        end)
    end)
end
